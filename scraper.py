import requests
import time
import json
import logging
import os
from bs4 import BeautifulSoup
from config import GRAPHQL_URL, BATCH_SIZE, REQUEST_DELAY
from database import init_db, upsert_course, commit_db, close_db

# Configure Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("scraper.log"),
        logging.StreamHandler()
    ]
)

CURSOR_FILE = "cursor_state.txt"

def save_cursor(cursor):
    if cursor:
        with open(CURSOR_FILE, "w") as f:
            f.write(cursor)

def load_cursor():
    if os.path.exists(CURSOR_FILE):
        with open(CURSOR_FILE, "r") as f:
            return f.read().strip()
    return None

def parse_swayam_json(response):
    """
    Parses SWAYAM API response, stripping the JSON hijacking protection prefix.
    Prefix: )]}'
    """
    text = response.text.strip()
    if text.startswith(")]}'"):
        text = text[4:]
    return json.loads(text)

def fetch_course_details(course_url):
    """
    Visits the course preview page to extract Eligibility and other details.
    """
    if not course_url:
        return None

    try:
        # Respect rate limits
        time.sleep(REQUEST_DELAY)
        
        # Add headers to mimic a browser slightly, though not strictly required for public pages
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        response = requests.get(course_url, headers=headers, timeout=15)
        
        if response.status_code != 200:
            logging.warning(f"Failed to fetch details for {course_url} (Status: {response.status_code})")
            return None

        soup = BeautifulSoup(response.text, 'html.parser')
        
        eligibility_text = ""
        description_text = ""
        
        # Logic to find Eligibility and Description: Look for headers
        headers = soup.find_all(['h3', 'h4', 'strong', 'b'])
        for header in headers:
            header_text = header.get_text().lower()
            
            # Extract Eligibility
            if 'eligibility' in header_text and not eligibility_text:
                content = header.find_next(['div', 'p', 'ul'])
                if content:
                    eligibility_text = content.get_text(strip=True)
            
            # Extract Description (About Course)
            if ('about' in header_text or 'course layout' in header_text) and not description_text:
                content = header.find_next(['div', 'p'])
                if content:
                    description_text = content.get_text(strip=True)
        
        return {
            "eligibility": eligibility_text,
            "description": description_text
        }

    except Exception as e:
        logging.error(f"Error scraping details for {course_url}: {e}")
        return None

def process_node(node):
    """
    Normalizes GraphQL node data and merges with scraped details.
    """
    # 1. Extract Core Fields
    course_link = node.get('url')
    
    # 2. Scrape Detail Page
    logging.info(f"Processing: {node.get('title')}")
    details = fetch_course_details(course_link) or {}

    # 3. Prepare Core Data
    # FIXED: Handle category as dict or list safely
    category_data = node.get('category')
    category_name = None
    
    if isinstance(category_data, dict):
        category_name = category_data.get('name')
    elif isinstance(category_data, list) and len(category_data) > 0:
        category_name = category_data[0].get('name')
    
    # Prioritize scraped description, fallback to GraphQL summary
    description = details.get('description')
    if not description:
        description = node.get('explorerSummary')

    course_data = {
        'course_name': node.get('title'),
        'description': description,
        'eligibility': details.get('eligibility'),
        'duration_weeks': node.get('weeks'),
        'hours': node.get('estimatedWorkload'),
        'course_link': course_link,
        'provider_name': node.get('instructorInstitute'),
        'category': category_name,
        'faculty_name': node.get('explorerInstructorName'),
    }

    # 4. Prepare Miscellaneous Data (Everything else)
    misc_data = node.copy()
    keys_to_remove = ['title', 'explorerSummary', 'weeks', 'estimatedWorkload', 
                      'url', 'instructorInstitute', 'explorerInstructorName', 'category']
    for key in keys_to_remove:
        misc_data.pop(key, None)
    
    # Add any extra scraped details to misc
    for k, v in details.items():
        if k not in course_data:
            misc_data[k] = v

    course_data['miscellaneous'] = misc_data
    
    return course_data

def run_scraper():
    logging.info("Starting SWAYAM Scraper...")
    init_db()

    has_next_page = True
    # cursor = load_cursor() # Resume from last saved state
    cursor = None # Force start from the beginning
    
    # Delete the saved cursor file if it exists to ensure a fresh start
    if os.path.exists(CURSOR_FILE):
        os.remove(CURSOR_FILE)

    total_processed = 0
    
    # Batch commit settings
    pending_commits = 0
    BATCH_COMMIT_SIZE = 20

    try:
        while has_next_page:
            logging.info(f"--- Fetching batch (Cursor: {cursor}) ---")
            
            # Construct GraphQL query dynamically for GET request
            # We inject the cursor directly into the string
            after_param = f', after: "{cursor}"' if cursor else ""
            
            query = f"""
            {{
              courseList(
                args: {{
                  status: "Upcoming",
                  includeClosed: false
                }},
                first: {BATCH_SIZE}{after_param}
              ) {{
                edges {{
                  node {{
                    id
                    title
                    url
                    explorerSummary
                    explorerInstructorName
                    instructorInstitute
                    estimatedWorkload
                    weeks
                    category {{
                      name
                    }}
                    credits
                    ncCode
                    enrollment {{
                       enrolled
                    }}
                    startDate
                    endDate
                    examDate
                    nodeCode
                  }}
                }}
                pageInfo {{
                  endCursor
                  hasNextPage
                }}
              }}
            }}
            """

            # Use GET with 'q' parameter
            params = {
                "q": query
            }

            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'application/json',
                'Referer': 'https://swayam.gov.in/explorer'
            }

            try:
                # CHANGED: POST -> GET, json -> params
                response = requests.get(GRAPHQL_URL, params=params, headers=headers, timeout=30)
                
                # Check Content-Type (Relaxed check for javascript/json)
                content_type = response.headers.get("content-type", "")
                if "json" not in content_type and "javascript" not in content_type:
                    logging.error(f"Error: Received unexpected content type ({content_type})")
                    logging.debug(f"Response body preview: {response.text[:200]}...")
                    break

                if response.status_code != 200:
                    logging.error(f"Request failed with status {response.status_code}")
                    break

                # CHANGED: Use custom parser instead of response.json()
                try:
                    data = parse_swayam_json(response)
                    
                    # Verification steps
                    logging.debug(f"Top-level keys: {data.keys()}")

                except json.JSONDecodeError as e:
                    logging.error(f"JSON Decode Error: {e}")
                    logging.debug(f"Raw text preview: {response.text[:100]}")
                    break
                
                # CHANGED: Only break if errors list is NOT empty (None or [] is fine)
                if data.get('errors'):
                    logging.error(f"GraphQL Error: {data['errors']}")
                    break

                course_list = data.get('data', {}).get('courseList', {})
                edges = course_list.get('edges', [])
                page_info = course_list.get('pageInfo', {})

                logging.info(f"Courses in batch: {len(edges)}")

                if not edges:
                    logging.info("No more courses found.")
                    break

                for edge in edges:
                    node = edge.get('node')
                    if node:
                        normalized_data = process_node(node)
                        upsert_course(normalized_data)
                        total_processed += 1
                        
                        # Batch Commit Logic
                        pending_commits += 1
                        if pending_commits >= BATCH_COMMIT_SIZE:
                            commit_db()
                            pending_commits = 0

                # Update Pagination
                cursor = page_info.get('endCursor')
                save_cursor(cursor) # Save state for resume capability
                has_next_page = page_info.get('hasNextPage')
                
                # Commit any remaining records in this batch before sleeping
                commit_db()
                pending_commits = 0
                
                # Rate limiting between batches
                time.sleep(1) 

            except Exception as e:
                logging.critical(f"Critical Error: {e}")
                break
    except Exception as e:
        logging.critical(f"Critical Error: {e}")
    finally:
        # Ensure we commit and close properly even if an error occurs
        commit_db()
        close_db()
        logging.info(f"Scraping complete. Total courses processed: {total_processed}")

if __name__ == "__main__":
    run_scraper()
