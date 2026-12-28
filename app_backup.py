
# from flask import (
#     Flask, render_template, request, redirect,
#     url_for, flash, send_from_directory
# )
# import sqlite3
# import os
# import uuid
# import re
# from pypdf import PdfReader
# from docx import Document
# from sklearn.feature_extraction.text import TfidfVectorizer
# from sklearn.metrics.pairwise import cosine_similarity
# from dotenv import load_dotenv
# from werkzeug.security import generate_password_hash, check_password_hash
# from werkzeug.utils import secure_filename
# from flask_login import (
#     LoginManager, UserMixin, login_user,
#     logout_user, login_required, current_user
# )
# from flask_wtf.csrf import CSRFProtect

# load_dotenv()

# app = Flask(__name__)

# app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")
# app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

# app.config.update(
#     SESSION_COOKIE_HTTPONLY=True,
#     SESSION_COOKIE_SAMESITE="Lax"
# )

# if not app.config["SECRET_KEY"]:
#     raise RuntimeError("SECRET_KEY is missing from .env file")

# csrf = CSRFProtect(app)

# login_manager = LoginManager()
# login_manager.init_app(app)
# login_manager.login_view = "login"
# login_manager.session_protection = "strong"

# # Resume upload configuration
# UPLOAD_FOLDER = os.path.join(app.root_path, "uploads")
# ALLOWED_EXTENSIONS = {"pdf", "docx"}

# app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

# os.makedirs(UPLOAD_FOLDER, exist_ok=True)


# # Database connection
# def get_db_connection():
#     conn = sqlite3.connect("database.db")
#     conn.row_factory = sqlite3.Row
#     return conn


# # User class
# class User(UserMixin):

#     def __init__(self, id, name, email, password_hash):
#         self.id = id
#         self.name = name
#         self.email = email
#         self.password_hash = password_hash

#     @staticmethod
#     def get_by_id(user_id):
#         conn = get_db_connection()

#         user = conn.execute(
#             "SELECT * FROM users WHERE id = ?",
#             (user_id,)
#         ).fetchone()

#         conn.close()

#         if user:
#             return User(
#                 user["id"],
#                 user["name"],
#                 user["email"],
#                 user["password_hash"]
#             )

#         return None


# @login_manager.user_loader
# def load_user(user_id):
#     return User.get_by_id(user_id)


# # Create database tables
# def create_table():

#     conn = get_db_connection()

#     conn.execute("""
#         CREATE TABLE IF NOT EXISTS users (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             name TEXT NOT NULL,
#             email TEXT NOT NULL UNIQUE,
#             password_hash TEXT NOT NULL
#         )
#     """)

#     conn.execute("""
#         CREATE TABLE IF NOT EXISTS applications (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             company TEXT NOT NULL,
#             role TEXT NOT NULL,
#             location TEXT,
#             applied_date TEXT,
#             status TEXT NOT NULL DEFAULT 'Applied'
#         )
#     """)

#     columns = conn.execute(
#         "PRAGMA table_info(applications)"
#     ).fetchall()

#     column_names = [column["name"] for column in columns]

#     if "user_id" not in column_names:
#         conn.execute("""
#             ALTER TABLE applications
#             ADD COLUMN user_id INTEGER REFERENCES users(id)
#         """)

#     # Resume table
#     conn.execute("""
#         CREATE TABLE IF NOT EXISTS resumes (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             user_id INTEGER NOT NULL,
#             original_filename TEXT NOT NULL,
#             stored_filename TEXT NOT NULL,
#             uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
#             FOREIGN KEY (user_id) REFERENCES users(id)
#         )
#     """)

#     conn.commit()
#     conn.close()


# # Check allowed file extensions
# def allowed_file(filename):
#     return (
#         "." in filename
#         and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
#     )
# def extract_resume_text(file_path, filename):

#     extension = filename.rsplit(".", 1)[1].lower()

#     if extension == "pdf":
#         reader = PdfReader(file_path)

#         text = ""

#         for page in reader.pages:
#             text += page.extract_text() or ""

#         return text

#     elif extension == "docx":
#         document = Document(file_path)

#         text = "\n".join(
#             paragraph.text for paragraph in document.paragraphs
#         )

#         return text

#     return ""
# def extract_skills(text):

#     skills_list = [
#         "Python",
#         "Java",
#         "C++",
#         "SQL",
#         "HTML",
#         "CSS",
#         "JavaScript",
#         "React",
#         "Node.js",
#         "Flask",
#         "Django",
#         "Machine Learning",
#         "Deep Learning",
#         "Data Science",
#         "Data Structures",
#         "Problem Solving",
#         "Communication",
#         "Git",
#         "AWS",
#         "Docker",
#         "Pandas",
#         "NumPy",
#         "Scikit-learn"
#     ]

#     found_skills = []

#     for skill in skills_list:

#         pattern = r"(?<![a-z0-9])" + re.escape(skill) + r"(?![a-z0-9])"

#         if re.search(pattern, text, re.IGNORECASE):
#             found_skills.append(skill)

#     return found_skills

# # Signup
# @app.route("/signup", methods=["GET", "POST"])
# def signup():

#     if request.method == "POST":

#         name = request.form.get("name", "").strip()
#         email = request.form.get("email", "").strip().lower()
#         password = request.form.get("password", "")

#         if not name or not email or not password:
#             flash("All fields are required.")
#             return redirect(url_for("signup"))

#         if "@" not in email or "." not in email.split("@")[-1]:
#             flash("Please enter a valid email address.")
#             return redirect(url_for("signup"))

#         if len(password) < 12:
#             flash("Password must contain at least 12 characters.")
#             return redirect(url_for("signup"))

#         if not any(c.isupper() for c in password):
#             flash("Password must contain an uppercase letter.")
#             return redirect(url_for("signup"))

#         if not any(c.islower() for c in password):
#             flash("Password must contain a lowercase letter.")
#             return redirect(url_for("signup"))

#         if not any(c.isdigit() for c in password):
#             flash("Password must contain a number.")
#             return redirect(url_for("signup"))

#         if not any(not c.isalnum() for c in password):
#             flash("Password must contain a special character.")
#             return redirect(url_for("signup"))

#         conn = get_db_connection()

#         existing_user = conn.execute(
#             "SELECT id FROM users WHERE email = ?",
#             (email,)
#         ).fetchone()

#         if existing_user:
#             conn.close()
#             flash("This email is already registered.")
#             return redirect(url_for("signup"))

#         password_hash = generate_password_hash(password)

#         conn.execute("""
#             INSERT INTO users (name, email, password_hash)
#             VALUES (?, ?, ?)
#         """, (name, email, password_hash))

#         conn.commit()
#         conn.close()

#         flash("Account created successfully! Please login.")
#         return redirect(url_for("login"))

#     return render_template("signup.html")


# # Login
# @app.route("/login", methods=["GET", "POST"])
# def login():

#     if request.method == "POST":

#         email = request.form.get("email", "").strip().lower()
#         password = request.form.get("password", "")

#         conn = get_db_connection()

#         user_data = conn.execute(
#             "SELECT * FROM users WHERE email = ?",
#             (email,)
#         ).fetchone()

#         conn.close()

#         if user_data and check_password_hash(
#             user_data["password_hash"], password
#         ):

#             user = User(
#                 user_data["id"],
#                 user_data["name"],
#                 user_data["email"],
#                 user_data["password_hash"]
#             )

#             login_user(user)
#             return redirect(url_for("index"))

#         flash("Invalid email or password.")

#     return render_template("login.html")


# # Logout
# @app.route("/logout", methods=["POST"])
# @login_required
# def logout():

#     logout_user()
#     flash("You have been logged out.")

#     return redirect(url_for("login"))


# # Home
# @app.route("/")
# def home():

#     if current_user.is_authenticated:
#         return redirect(url_for("index"))

#     return redirect(url_for("login"))


# # Dashboard
# @app.route("/dashboard")
# @login_required
# def index():

#     conn = get_db_connection()

#     search = request.args.get("search", "")
#     status_filter = request.args.get("status", "")

#     query = "SELECT * FROM applications WHERE user_id = ?"
#     params = [current_user.id]

#     if search:
#         query += """ AND (
#             company LIKE ? OR
#             role LIKE ? OR
#             location LIKE ?
#         )"""

#         search_value = f"%{search}%"
#         params.extend([search_value, search_value, search_value])

#     if status_filter:
#         query += " AND status = ?"
#         params.append(status_filter)

#     query += " ORDER BY id DESC"

#     applications = conn.execute(query, params).fetchall()

#     total = conn.execute(
#         "SELECT COUNT(*) FROM applications WHERE user_id = ?",
#         (current_user.id,)
#     ).fetchone()[0]

#     applied = conn.execute(
#         "SELECT COUNT(*) FROM applications WHERE user_id = ? AND status = 'Applied'",
#         (current_user.id,)
#     ).fetchone()[0]

#     interview = conn.execute(
#         "SELECT COUNT(*) FROM applications WHERE user_id = ? AND status = 'Interview'",
#         (current_user.id,)
#     ).fetchone()[0]

#     selected = conn.execute(
#         "SELECT COUNT(*) FROM applications WHERE user_id = ? AND status = 'Selected'",
#         (current_user.id,)
#     ).fetchone()[0]

#     rejected = conn.execute(
#         "SELECT COUNT(*) FROM applications WHERE user_id = ? AND status = 'Rejected'",
#         (current_user.id,)
#     ).fetchone()[0]

#     # Fetch only the logged-in user's resumes
#     resumes = conn.execute(
#         "SELECT * FROM resumes WHERE user_id = ? ORDER BY id DESC",
#         (current_user.id,)
#     ).fetchall()

#     conn.close()

#     return render_template(
#         "index.html",
#         applications=applications,
#         resumes=resumes,
#         stats={
#             "total": total,
#             "applied": applied,
#             "interview": interview,
#             "selected": selected,
#             "rejected": rejected
#         },
#         search=search,
#         status_filter=status_filter
#     )


# # Add application
# @app.route("/add", methods=["POST"])
# @login_required
# def add_application():

#     company = request.form.get("company", "").strip()
#     role = request.form.get("role", "").strip()
#     location = request.form.get("location", "").strip()
#     applied_date = request.form.get("applied_date", "").strip()
#     status = request.form.get("status", "Applied")

#     if not company or not role:
#         flash("Company and job role are required.")
#         return redirect(url_for("index"))

#     if status not in ["Applied", "Interview", "Selected", "Rejected"]:
#         flash("Invalid application status.")
#         return redirect(url_for("index"))

#     conn = get_db_connection()

#     conn.execute("""
#         INSERT INTO applications
#         (company, role, location, applied_date, status, user_id)
#         VALUES (?, ?, ?, ?, ?, ?)
#     """, (company, role, location, applied_date, status, current_user.id))

#     conn.commit()
#     conn.close()

#     flash("Application added successfully!")
#     return redirect(url_for("index"))


# # Update application status
# @app.route("/update/<int:id>", methods=["POST"])
# @login_required
# def update_application(id):

#     status = request.form.get("status")

#     if status not in ["Applied", "Interview", "Selected", "Rejected"]:
#         flash("Invalid status.")
#         return redirect(url_for("index"))

#     conn = get_db_connection()

#     conn.execute("""
#         UPDATE applications
#         SET status = ?
#         WHERE id = ? AND user_id = ?
#     """, (status, id, current_user.id))

#     conn.commit()
#     conn.close()

#     flash("Application updated successfully!")
#     return redirect(url_for("index"))


# # Delete application
# @app.route("/delete/<int:id>", methods=["POST"])
# @login_required
# def delete_application(id):

#     conn = get_db_connection()

#     conn.execute(
#         "DELETE FROM applications WHERE id = ? AND user_id = ?",
#         (id, current_user.id)
#     )

#     conn.commit()
#     conn.close()

#     flash("Application deleted successfully!")
#     return redirect(url_for("index"))


# # Upload resume
# @app.route("/upload-resume", methods=["POST"])
# @login_required
# def upload_resume():

#     if "resume" not in request.files:
#         flash("Please select a resume.")
#         return redirect(url_for("index"))

#     file = request.files["resume"]

#     if file.filename == "":
#         flash("No file selected.")
#         return redirect(url_for("index"))

#     if not allowed_file(file.filename):
#         flash("Only PDF and DOCX files are allowed.")
#         return redirect(url_for("index"))

#     # Check file signature
#     signature = file.stream.read(4)
#     file.stream.seek(0)

#     extension = file.filename.rsplit(".", 1)[1].lower()

#     if extension == "pdf" and not signature.startswith(b"%PDF"):
#         flash("Invalid PDF file.")
#         return redirect(url_for("index"))

#     if extension == "docx" and not signature.startswith(b"PK"):
#         flash("Invalid DOCX file.")
#         return redirect(url_for("index"))

#     original_filename = secure_filename(file.filename)

#     if not original_filename:
#         flash("Invalid filename.")
#         return redirect(url_for("index"))

#     # Generate a unique storage name
#     stored_filename = f"{uuid.uuid4().hex}.{extension}"

#     file_path = os.path.join(UPLOAD_FOLDER, stored_filename)

#     file.save(file_path)

#     conn = get_db_connection()

#     conn.execute("""
#         INSERT INTO resumes
#         (user_id, original_filename, stored_filename)
#         VALUES (?, ?, ?)
#     """, (
#         current_user.id,
#         original_filename,
#         stored_filename
#     ))

#     conn.commit()
#     conn.close()

#     flash("Resume uploaded successfully!")

#     return redirect(url_for("index"))


# # Download resume
# @app.route("/download-resume/<int:resume_id>")
# @login_required
# def download_resume(resume_id):

#     conn = get_db_connection()

#     resume = conn.execute("""
#         SELECT * FROM resumes
#         WHERE id = ? AND user_id = ?
#     """, (resume_id, current_user.id)).fetchone()

#     conn.close()

#     if not resume:
#         flash("Resume not found.")
#         return redirect(url_for("index"))

#     return send_from_directory(
#         UPLOAD_FOLDER,
#         resume["stored_filename"],
#         as_attachment=True,
#         download_name=resume["original_filename"]
#     )


# # Delete resume
# @app.route("/delete-resume/<int:resume_id>", methods=["POST"])
# @login_required
# def delete_resume(resume_id):

#     conn = get_db_connection()

#     resume = conn.execute("""
#         SELECT * FROM resumes
#         WHERE id = ? AND user_id = ?
#     """, (resume_id, current_user.id)).fetchone()

#     if not resume:
#         conn.close()
#         flash("Resume not found.")
#         return redirect(url_for("index"))

#     file_path = os.path.join(
#         UPLOAD_FOLDER,
#         resume["stored_filename"]
#     )

#     conn.execute("""
#         DELETE FROM resumes
#         WHERE id = ? AND user_id = ?
#     """, (resume_id, current_user.id))

#     conn.commit()
#     conn.close()

#     if os.path.isfile(file_path):
#         os.remove(file_path)

#     flash("Resume deleted successfully!")

#     return redirect(url_for("index"))


# # File size error
# @app.errorhandler(413)
# def file_too_large(error):

#     flash("File is too large. Maximum allowed size is 5 MB.")

#     return redirect(url_for("index"))

# @app.route("/analyze-resume/<int:resume_id>", methods=["GET", "POST"])
# @login_required
# def analyze_resume(resume_id):

#     conn = get_db_connection()

#     resume = conn.execute("""
#         SELECT * FROM resumes
#         WHERE id = ? AND user_id = ?
#     """, (resume_id, current_user.id)).fetchone()

#     conn.close()

#     if not resume:
#         flash("Resume not found.")
#         return redirect(url_for("index"))

#     if request.method == "POST":

#         job_description = request.form.get(
#             "job_description", ""
#         ).strip()

#         if not job_description:
#             flash("Please enter a job description.")
#             return redirect(
#                 url_for("analyze_resume", resume_id=resume_id)
#             )

#         file_path = os.path.join(
#             UPLOAD_FOLDER,
#             resume["stored_filename"]
#         )

#         try:
#             resume_text = extract_resume_text(
#                 file_path,
#                 resume["original_filename"]
#             )

#             if not resume_text.strip():
#                 flash(
#                     "No readable text found. "
#                     "The PDF may be scanned or image-based."
#                 )
#                 return redirect(
#                     url_for("analyze_resume", resume_id=resume_id)
#                 )

#             # Limit text size for processing
#             resume_text = resume_text[:100000]
#             job_description = job_description[:100000]

#             # Extract skills
#             resume_skills = extract_skills(resume_text)
#             job_skills = extract_skills(job_description)

#             matched_skills = [
#                 skill for skill in job_skills
#                 if skill in resume_skills
#             ]

#             missing_skills = [
#                 skill for skill in job_skills
#                 if skill not in resume_skills
#             ]

#             # TF-IDF and Cosine Similarity
#             vectorizer = TfidfVectorizer(
#                 stop_words="english",
#                 ngram_range=(1, 2)
#             )

#             vectors = vectorizer.fit_transform([
#                 resume_text,
#                 job_description
#             ])

#             similarity = cosine_similarity(
#                 vectors[0:1],
#                 vectors[1:2]
#             )[0][0]

#             match_percentage = round(
#                 similarity * 100, 2
#             )

#             result = {
#                 "match_percentage": match_percentage,
#                 "resume_skills": resume_skills,
#                 "job_skills": job_skills,
#                 "matched_skills": matched_skills,
#                 "missing_skills": missing_skills
#             }

#             return render_template(
#                 "analyze_resume.html",
#                 resume=resume,
#                 result=result
#             )

#         except Exception as error:
#             app.logger.exception("Resume analysis failed")
#             flash(
#                 "Unable to analyze this resume. "
#                 "Please check the file and try again."
#             )

#             return redirect(
#                 url_for("analyze_resume", resume_id=resume_id)
#             )

#     return render_template(
#         "analyze_resume.html",
#         resume=resume,
#         result=None
#     )

# if __name__ == "__main__":
#     create_table()
#     app.run(debug=True)

