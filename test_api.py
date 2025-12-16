import requests

BASE_URL = "https://swayam.gov.in/modules/gql/query"

# Minimal query to test connection
graphql_query = """
{
  courseList(
    args: {
      includeClosed: false
      status: "Upcoming"
    },
    first: 5
  ) {
    edges {
      node {
        title
        url
      }
    }
    pageInfo {
      hasNextPage
      endCursor
    }
  }
}
"""

params = {
    "q": graphql_query
}

print("Testing API connection...")
try:
    # Use GET instead of POST
    response = requests.get(BASE_URL, params=params, headers={
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    })

    print("Status:", response.status_code)
    print("Content-Type:", response.headers.get("content-type"))
    
    if response.status_code == 200:
        if response.headers.get("content-type", "").startswith("application/json"):
            data = response.json()
            print("Success! Received JSON.")
            courses = data.get('data', {}).get('courseList', {}).get('edges', [])
            print(f"Found {len(courses)} courses.")
            for edge in courses:
                print("-", edge['node']['title'])
        else:
            print("Error: Response is not JSON.")
            print(response.text[:500])
    else:
        print("Request failed.")
        print(response.text[:500])

except Exception as e:
    print(f"Connection error: {e}")
