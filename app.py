
from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, send_from_directory
)
import sqlite3
import os
import uuid
import re
import zipfile
from contextlib import contextmanager

from pypdf import PdfReader
from docx import Document
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from dotenv import load_dotenv

from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from flask_login import (
    LoginManager, UserMixin, login_user,
    logout_user, login_required, current_user
)
from flask_wtf.csrf import CSRFProtect

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

load_dotenv()

app = Flask(__name__)

app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax"
)

if not app.config["SECRET_KEY"]:
    raise RuntimeError("SECRET_KEY is missing from .env file")

csrf = CSRFProtect(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"
login_manager.session_protection = "strong"

BASE_DIR = app.root_path

DATABASE = os.path.join(BASE_DIR, "database.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")

ALLOWED_EXTENSIONS = {"pdf", "docx"}
ALLOWED_STATUSES = {"Applied", "Interview", "Selected", "Rejected"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# --------------------------------------------------
# DATABASE CONNECTION
# --------------------------------------------------

@contextmanager
def get_db_connection():

    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    try:
        with conn:
            yield conn
    finally:
        conn.close()

# --------------------------------------------------
# USER CLASS
# --------------------------------------------------

class User(UserMixin):

    def __init__(self, id, name, email, password_hash):
        self.id = id
        self.name = name
        self.email = email
        self.password_hash = password_hash

    @staticmethod
    def get_by_id(user_id):

        with get_db_connection() as conn:

            user = conn.execute(
                "SELECT * FROM users WHERE id = ?",
                (user_id,)
            ).fetchone()

        if user:
            return User(
                user["id"],
                user["name"],
                user["email"],
                user["password_hash"]
            )

        return None

@login_manager.user_loader
def load_user(user_id):
    return User.get_by_id(user_id)

# --------------------------------------------------
# DATABASE TABLES AND MIGRATION
# --------------------------------------------------

def create_table():

    with get_db_connection() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company TEXT NOT NULL,
                role TEXT NOT NULL,
                location TEXT,
                applied_date TEXT,
                status TEXT NOT NULL DEFAULT 'Applied'
            )
        """)

        columns = conn.execute(
            "PRAGMA table_info(applications)"
        ).fetchall()

        column_names = [column["name"] for column in columns]

        if "user_id" not in column_names:
            conn.execute("""
                ALTER TABLE applications
                ADD COLUMN user_id INTEGER REFERENCES users(id)
            """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS resumes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                original_filename TEXT NOT NULL,
                stored_filename TEXT NOT NULL,
                uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

# --------------------------------------------------
# VALIDATION HELPERS
# --------------------------------------------------

def allowed_file(filename):

    return (
        bool(filename)
        and "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )

def valid_email(email):

    pattern = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

    return bool(re.fullmatch(pattern, email))

def valid_password(password):

    return (
        12 <= len(password) <= 128
        and any(char.isupper() for char in password)
        and any(char.islower() for char in password)
        and any(char.isdigit() for char in password)
        and any(not char.isalnum() for char in password)
    )

def validate_resume_file(file_path, extension):

    try:

        if extension == "pdf":

            reader = PdfReader(file_path, strict=True)

            if reader.is_encrypted:
                return False

            if len(reader.pages) == 0:
                return False

            return True

        if extension == "docx":

            if not zipfile.is_zipfile(file_path):
                return False

            with zipfile.ZipFile(file_path) as archive:

                required_files = {
                    "[Content_Types].xml",
                    "word/document.xml"
                }

                if not required_files.issubset(set(archive.namelist())):
                    return False

            Document(file_path)

            return True

    except Exception:
        app.logger.exception("Resume file validation failed")
        return False

    return False

# --------------------------------------------------
# RESUME TEXT EXTRACTION
# --------------------------------------------------

def extract_resume_text(file_path, filename):

    extension = filename.rsplit(".", 1)[1].lower()

    if extension == "pdf":

        reader = PdfReader(file_path)

        text = ""

        for page in reader.pages:
            text += (page.extract_text() or "") + "\n"

        return text

    if extension == "docx":

        document = Document(file_path)

        paragraphs = [
            paragraph.text
            for paragraph in document.paragraphs
        ]

        return "\n".join(paragraphs)

    return ""

# --------------------------------------------------
# SKILL EXTRACTION
# --------------------------------------------------


def extract_skills(text):

    skills_list = {
        "Programming Languages": [
            "Python", "Java", "C++", "C", "JavaScript",
            "TypeScript", "PHP"
        ],

        "Web Development": [
            "HTML", "CSS", "React", "Node.js",
            "Flask", "Django", "Bootstrap", "REST API"
        ],

        "Database": [
            "SQL", "MySQL", "PostgreSQL", "SQLite",
            "MongoDB"
        ],

        "Data Science & AI": [
            "Machine Learning", "Deep Learning",
            "Data Science", "Pandas", "NumPy",
            "Scikit-learn", "TensorFlow", "PyTorch",
            "Natural Language Processing"
        ],

        "Computer Science Fundamentals": [
            "Data Structures", "Algorithms",
            "Object Oriented Programming",
            "Operating Systems", "Computer Networks",
            "Problem Solving"
        ],

        "Tools & Cloud": [
            "Git", "GitHub", "AWS", "Docker",
            "Linux", "VS Code"
        ],

        "Soft Skills": [
            "Communication", "Teamwork",
            "Leadership", "Time Management"
        ]
    }

    found_skills = {}

    for category, skills in skills_list.items():

        found = []

        for skill in skills:

            if skill == "C":
                pattern = r"(?<![a-z0-9])C(?![a-z0-9+])"
            else:
                pattern = (
                    r"(?<![a-z0-9])"
                    + re.escape(skill)
                    + r"(?![a-z0-9])"
                )

            if re.search(pattern, text, re.IGNORECASE):
                found.append(skill)

        if found:
            found_skills[category] = found

    return found_skills

# --------------------------------------------------
# SIGNUP
# --------------------------------------------------

@app.route("/signup", methods=["GET", "POST"])
def signup():

    if current_user.is_authenticated:
        return redirect(url_for("index"))

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or not password:
            flash("All fields are required.")
            return redirect(url_for("signup"))

        if len(name) > 80:
            flash("Name must not exceed 80 characters.")
            return redirect(url_for("signup"))

        if len(email) > 254 or not valid_email(email):
            flash("Please enter a valid email address.")
            return redirect(url_for("signup"))

        if not valid_password(password):
            flash(
                "Password must be 12-128 characters and contain "
                "uppercase, lowercase, number and special character."
            )
            return redirect(url_for("signup"))

        password_hash = generate_password_hash(password)

        try:

            with get_db_connection() as conn:

                conn.execute("""
                    INSERT INTO users (name, email, password_hash)
                    VALUES (?, ?, ?)
                """, (name, email, password_hash))

        except sqlite3.IntegrityError:

            flash("This email is already registered.")
            return redirect(url_for("signup"))

        flash("Account created successfully! Please login.")
        return redirect(url_for("login"))

    return render_template("signup.html")

# --------------------------------------------------
# LOGIN
# --------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if current_user.is_authenticated:
        return redirect(url_for("index"))

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        with get_db_connection() as conn:

            user_data = conn.execute(
                "SELECT * FROM users WHERE email = ?",
                (email,)
            ).fetchone()

        if user_data and check_password_hash(
            user_data["password_hash"], password
        ):

            user = User(
                user_data["id"],
                user_data["name"],
                user_data["email"],
                user_data["password_hash"]
            )

            login_user(user)
            return redirect(url_for("index"))

        flash("Invalid email or password.")

    return render_template("login.html")

# --------------------------------------------------
# LOGOUT
# --------------------------------------------------

@app.route("/logout", methods=["POST"])
@login_required
def logout():

    logout_user()

    flash("You have been logged out.")

    return redirect(url_for("login"))

# --------------------------------------------------
# HOME
# --------------------------------------------------

@app.route("/")
def home():

    if current_user.is_authenticated:
        return redirect(url_for("index"))

    return redirect(url_for("login"))

# --------------------------------------------------
# DASHBOARD
# --------------------------------------------------

@app.route("/dashboard")
@login_required
def index():

    with get_db_connection() as conn:
        total = conn.execute(
            "SELECT COUNT(*) FROM applications WHERE user_id = ?",
            (current_user.id,)
        ).fetchone()[0]

        applied = conn.execute(
            "SELECT COUNT(*) FROM applications WHERE user_id = ? AND status = 'Applied'",
            (current_user.id,)
        ).fetchone()[0]

        interview = conn.execute(
            "SELECT COUNT(*) FROM applications WHERE user_id = ? AND status = 'Interview'",
            (current_user.id,)
        ).fetchone()[0]

        selected = conn.execute(
            "SELECT COUNT(*) FROM applications WHERE user_id = ? AND status = 'Selected'",
            (current_user.id,)
        ).fetchone()[0]

        rejected = conn.execute(
            "SELECT COUNT(*) FROM applications WHERE user_id = ? AND status = 'Rejected'",
            (current_user.id,)
        ).fetchone()[0]

        monthly_rows = conn.execute("""
            SELECT month, total
            FROM (
                SELECT substr(applied_date, 1, 7) AS month,
                       COUNT(*) AS total
                FROM applications
                WHERE user_id = ?
                  AND applied_date IS NOT NULL
                  AND applied_date != ''
                GROUP BY substr(applied_date, 1, 7)
                ORDER BY month DESC
                LIMIT 12
            )
            ORDER BY month ASC
        """, (current_user.id,)).fetchall()

    selection_rate = round((selected / total) * 100, 1) if total else 0
    response_count = interview + selected + rejected
    response_rate = round((response_count / total) * 100, 1) if total else 0

    stats = {
        "total": total,
        "applied": applied,
        "interview": interview,
        "selected": selected,
        "rejected": rejected,
        "selection_rate": selection_rate,
        "response_rate": response_rate
    }

    return render_template(
        "index.html",
        stats=stats,
        monthly_labels=[row["month"] for row in monthly_rows],
        monthly_counts=[row["total"] for row in monthly_rows]
    )


def get_user_applications(search="", status_filter=""):
    """Return only the logged-in user's applications."""
    search = (search or "").strip()[:100]

    if status_filter not in ALLOWED_STATUSES:
        status_filter = ""

    query = "SELECT * FROM applications WHERE user_id = ?"
    params = [current_user.id]

    if search:
        query += """
            AND (
                company LIKE ?
                OR role LIKE ?
                OR location LIKE ?
            )
        """
        value = f"%{search}%"
        params.extend([value, value, value])

    if status_filter:
        query += " AND status = ?"
        params.append(status_filter)

    query += " ORDER BY id DESC"

    with get_db_connection() as conn:
        rows = conn.execute(query, params).fetchall()

    return rows


@app.route("/applications")
@login_required
def applications_page():
    applications = get_user_applications()
    return render_template("applications.html", applications=applications)


@app.route("/applications/add")
@login_required
def add_application_page():
    return render_template("add_application.html")


@app.route("/search")
@login_required
def search_page():
    search = request.args.get("search", "").strip()[:100]
    status_filter = request.args.get("status", "").strip()

    if status_filter not in ALLOWED_STATUSES:
        status_filter = ""

    applications = get_user_applications(search, status_filter)

    return render_template(
        "search.html",
        applications=applications,
        search=search,
        status_filter=status_filter
    )


@app.route("/resumes")
@login_required
def resumes_page():
    with get_db_connection() as conn:
        resumes = conn.execute(
            "SELECT * FROM resumes WHERE user_id = ? ORDER BY id DESC",
            (current_user.id,)
        ).fetchall()

    return render_template("resume.html", resumes=resumes)


# --------------------------------------------------
# ADD APPLICATION
# --------------------------------------------------

@app.route("/add", methods=["POST"])
@login_required
def add_application():

    company = request.form.get("company", "").strip()
    role = request.form.get("role", "").strip()
    location = request.form.get("location", "").strip()
    applied_date = request.form.get("applied_date", "").strip()
    status = request.form.get("status", "Applied").strip()

    if not company or not role:
        flash("Company and job role are required.")
        return redirect(url_for("add_application_page"))

    if len(company) > 100 or len(role) > 100 or len(location) > 100:
        flash("Company, role and location must not exceed 100 characters.")
        return redirect(url_for("add_application_page"))

    if status not in ALLOWED_STATUSES:
        flash("Invalid application status.")
        return redirect(url_for("applications_page"))

    with get_db_connection() as conn:

        conn.execute("""
            INSERT INTO applications
            (company, role, location, applied_date, status, user_id)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            company,
            role,
            location,
            applied_date,
            status,
            current_user.id
        ))

    flash("Application added successfully!")

    return redirect(url_for("applications_page"))

# --------------------------------------------------
# UPDATE APPLICATION
# --------------------------------------------------

@app.route("/update/<int:id>", methods=["POST"])
@login_required
def update_application(id):

    status = request.form.get("status", "").strip()

    if status not in ALLOWED_STATUSES:
        flash("Invalid status.")
        return redirect(url_for("applications_page"))

    with get_db_connection() as conn:

        cursor = conn.execute("""
            UPDATE applications
            SET status = ?
            WHERE id = ? AND user_id = ?
        """, (status, id, current_user.id))

    if cursor.rowcount == 0:
        flash("Application not found.")
    else:
        flash("Application updated successfully!")

    return redirect(url_for("applications_page"))

# --------------------------------------------------
# DELETE APPLICATION
# --------------------------------------------------

@app.route("/delete/<int:id>", methods=["POST"])
@login_required
def delete_application(id):

    with get_db_connection() as conn:

        cursor = conn.execute(
            "DELETE FROM applications WHERE id = ? AND user_id = ?",
            (id, current_user.id)
        )

    if cursor.rowcount == 0:
        flash("Application not found.")
    else:
        flash("Application deleted successfully!")

    return redirect(url_for("applications_page"))

# --------------------------------------------------
# UPLOAD RESUME
# --------------------------------------------------

@app.route("/upload-resume", methods=["POST"])
@login_required
def upload_resume():

    if "resume" not in request.files:
        flash("Please select a resume.")
        return redirect(url_for("resumes_page"))

    file = request.files["resume"]

    if not file or file.filename == "":
        flash("No file selected.")
        return redirect(url_for("resumes_page"))

    if not allowed_file(file.filename):
        flash("Only PDF and DOCX files are allowed.")
        return redirect(url_for("resumes_page"))

    original_filename = secure_filename(file.filename)

    if not original_filename:
        flash("Invalid filename.")
        return redirect(url_for("resumes_page"))

    extension = original_filename.rsplit(".", 1)[1].lower()

    stored_filename = f"{uuid.uuid4().hex}.{extension}"

    file_path = os.path.join(UPLOAD_FOLDER, stored_filename)

    try:

        file.save(file_path)

        if not validate_resume_file(file_path, extension):
            os.remove(file_path)
            flash("Invalid or corrupted resume file.")
            return redirect(url_for("resumes_page"))

        with get_db_connection() as conn:

            conn.execute("""
                INSERT INTO resumes
                (user_id, original_filename, stored_filename)
                VALUES (?, ?, ?)
            """, (
                current_user.id,
                original_filename,
                stored_filename
            ))

    except Exception:

        if os.path.isfile(file_path):
            os.remove(file_path)

        app.logger.exception("Resume upload failed")

        flash("Unable to upload resume. Please try again.")
        return redirect(url_for("resumes_page"))

    flash("Resume uploaded successfully!")

    return redirect(url_for("resumes_page"))

# --------------------------------------------------
# DOWNLOAD RESUME
# --------------------------------------------------

@app.route("/download-resume/<int:resume_id>")
@login_required
def download_resume(resume_id):

    with get_db_connection() as conn:

        resume = conn.execute("""
            SELECT * FROM resumes
            WHERE id = ? AND user_id = ?
        """, (resume_id, current_user.id)).fetchone()

    if not resume:
        flash("Resume not found.")
        return redirect(url_for("resumes_page"))

    return send_from_directory(
        UPLOAD_FOLDER,
        resume["stored_filename"],
        as_attachment=True,
        download_name=resume["original_filename"]
    )

# --------------------------------------------------
# DELETE RESUME
# --------------------------------------------------

@app.route("/delete-resume/<int:resume_id>", methods=["POST"])
@login_required
def delete_resume(resume_id):

    with get_db_connection() as conn:

        resume = conn.execute("""
            SELECT * FROM resumes
            WHERE id = ? AND user_id = ?
        """, (resume_id, current_user.id)).fetchone()

        if not resume:
            flash("Resume not found.")
            return redirect(url_for("resumes_page"))

        cursor = conn.execute("""
            DELETE FROM resumes
            WHERE id = ? AND user_id = ?
        """, (resume_id, current_user.id))

    if cursor.rowcount:

        file_path = os.path.join(
            UPLOAD_FOLDER,
            resume["stored_filename"]
        )

        try:
            if os.path.isfile(file_path):
                os.remove(file_path)
        except OSError:
            app.logger.exception("Unable to remove stored resume file")

        flash("Resume deleted successfully!")

    return redirect(url_for("resumes_page"))

# --------------------------------------------------
# FILE SIZE ERROR
# --------------------------------------------------

@app.errorhandler(413)
def file_too_large(error):

    flash("File is too large. Maximum allowed size is 5 MB.")

    if current_user.is_authenticated:
        return redirect(url_for("resumes_page"))

    return redirect(url_for("login"))

# --------------------------------------------------
# RESUME ANALYZER
# --------------------------------------------------

@app.route("/analyze-resume/<int:resume_id>", methods=["GET", "POST"])
@login_required
def analyze_resume(resume_id):

    with get_db_connection() as conn:

        resume = conn.execute("""
            SELECT * FROM resumes
            WHERE id = ? AND user_id = ?
        """, (resume_id, current_user.id)).fetchone()

    if not resume:
        flash("Resume not found.")
        return redirect(url_for("resumes_page"))

    result = None
    job_description = ""

    if request.method == "POST":

        job_description = request.form.get(
            "job_description", ""
        ).strip()

        if not job_description:
            flash("Please enter a job description.")

        elif len(job_description) > 100000:
            flash("Job description is too long. Maximum 100,000 characters.")

        else:

            file_path = os.path.join(
                UPLOAD_FOLDER,
                resume["stored_filename"]
            )

            try:

                if not os.path.isfile(file_path):
                    flash("Resume file is missing. Please upload it again.")

                else:

                    resume_text = extract_resume_text(
                        file_path,
                        resume["original_filename"]
                    )

                    resume_text = resume_text[:100000]

                    if not resume_text.strip():

                        flash(
                            "No readable text found. "
                            "The PDF may be scanned or image-based."
                        )

                    else:

                        resume_skills = extract_skills(resume_text)
                        job_skills = extract_skills(job_description)

                        matched_skills = {}
                        missing_skills = {}

                        for category, skills in job_skills.items():

                            resume_category_skills = resume_skills.get(
                                category, []
                            )

                            matched = [
                                skill for skill in skills
                                if skill in resume_category_skills
                            ]

                            missing = [
                                skill for skill in skills
                                if skill not in resume_category_skills
                            ]

                            if matched:
                                matched_skills[category] = matched

                            if missing:
                                missing_skills[category] = missing
                            
# Calculate skill matching percentage

                            total_job_skills = sum(
                                len(skills) for skills in job_skills.values()
                            )

                            total_matched_skills = sum(
                                len(skills) for skills in matched_skills.values()
                            )

                            skill_match_percentage = (
                                round(
                                    (total_matched_skills / total_job_skills) * 100,
                                    2
                                )
                                if total_job_skills > 0 else 0
                            )

                            # Generate improvement suggestions

                            improvement_suggestions = []

                            for category, skills in missing_skills.items():

                                for skill in skills:
                                    improvement_suggestions.append(
                                        f"Consider learning or highlighting {skill} "
                                        f"under {category}, if relevant to your experience."
                                    )

                            if total_job_skills == 0:
                                improvement_suggestions.append(
                                    "No recognized skills were detected in the job description. "
                                    "Try providing a more detailed job description."
                                )

                            elif not improvement_suggestions:
                                improvement_suggestions.append(
                                    "All recognized job skills are present in your resume. "
                                    "Make sure your experience and projects clearly demonstrate them."
                                )

                        vectorizer = TfidfVectorizer(
                            stop_words="english",
                            ngram_range=(1, 2)
                        )

                        vectors = vectorizer.fit_transform([
                            resume_text,
                            job_description
                        ])

                        similarity = cosine_similarity(
                            vectors[0:1],
                            vectors[1:2]
                        )[0][0]

                        match_percentage = round(
                            similarity * 100, 2
                        )

                        result = {
                            "match_percentage": match_percentage,
                            "resume_skills": resume_skills,
                            "job_skills": job_skills,
                            "matched_skills": matched_skills,
                            "missing_skills": missing_skills,
                            "skill_match_percentage": skill_match_percentage,
                            "improvement_suggestions": improvement_suggestions
                        }

            except Exception:

                app.logger.exception("Resume analysis failed")

                flash(
                    "Unable to analyze this resume. "
                    "Please check the file and try again."
                )

    return render_template(
        "analyze_resume.html",
        resume=resume,
        result=result,
        job_description=job_description
    )

# --------------------------------------------------
# APPLICATION START
# --------------------------------------------------

if __name__ == "__main__":

    create_table()

    app.run(
        debug=os.getenv("FLASK_DEBUG") == "1"
    )