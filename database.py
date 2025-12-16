import mysql.connector
import json
from config import DB_HOST, DB_USER, DB_PASSWORD, DB_NAME

# Global connection objects
_connection = None
_cursor = None

def _ensure_connection():
    """Ensures a global connection exists."""
    global _connection, _cursor
    if _connection is None or not _connection.is_connected():
        try:
            _connection = mysql.connector.connect(
                host=DB_HOST,
                user=DB_USER,
                password=DB_PASSWORD,
                database=DB_NAME
            )
            _cursor = _connection.cursor()
        except mysql.connector.Error as err:
            print(f"Error connecting to database: {err}")
            raise

def init_db():
    """Creates the swayam_courses table if it doesn't exist."""
    _ensure_connection()
    try:
        table_schema = """
        CREATE TABLE IF NOT EXISTS swayam_courses (
            id INT AUTO_INCREMENT PRIMARY KEY,
            course_name VARCHAR(512),
            description LONGTEXT,
            eligibility LONGTEXT,
            duration_weeks INT,
            hours VARCHAR(100),
            course_link VARCHAR(512) UNIQUE,
            provider_name VARCHAR(255),
            category VARCHAR(255),
            faculty_name VARCHAR(512),
            miscellaneous JSON,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
        );
        """
        _cursor.execute(table_schema)
        _connection.commit()
        print("Database table initialized successfully.")
    except mysql.connector.Error as err:
        print(f"Error initializing database: {err}")

def upsert_course(course_data):
    """Inserts or updates a course record using the persistent connection."""
    _ensure_connection()

    sql = """
    INSERT INTO swayam_courses (
        course_name, description, eligibility, duration_weeks, hours, 
        course_link, provider_name, category, faculty_name, miscellaneous
    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    ON DUPLICATE KEY UPDATE
        course_name = VALUES(course_name),
        description = VALUES(description),
        eligibility = VALUES(eligibility),
        duration_weeks = VALUES(duration_weeks),
        hours = VALUES(hours),
        provider_name = VALUES(provider_name),
        category = VALUES(category),
        faculty_name = VALUES(faculty_name),
        miscellaneous = VALUES(miscellaneous),
        updated_at = NOW();
    """

    core_values = (
        course_data.get('course_name'),
        course_data.get('description'),
        course_data.get('eligibility'),
        course_data.get('duration_weeks'),
        course_data.get('hours'),
        course_data.get('course_link'),
        course_data.get('provider_name'),
        course_data.get('category'),
        course_data.get('faculty_name'),
        json.dumps(course_data.get('miscellaneous', {}))
    )

    try:
        _cursor.execute(sql, core_values)
        # NOTE: We do NOT commit here anymore to save connections.
        # Commit is handled in batches in scraper.py
    except mysql.connector.Error as err:
        print(f"Error inserting course {course_data.get('course_name')}: {err}")

def commit_db():
    """Commits pending changes to the database."""
    if _connection and _connection.is_connected():
        _connection.commit()

def close_db():
    """Closes the global database connection."""
    global _connection, _cursor
    if _cursor:
        _cursor.close()
    if _connection and _connection.is_connected():
        _connection.close()
