from reportlab.platypus import SimpleDocTemplate, Paragraph
from reportlab.lib.styles import getSampleStyleSheet
from flask import send_file
from flask import Flask, render_template, request, redirect, url_for, session
from datetime import datetime
import pdfplumber
import sqlite3
import re

app = Flask(__name__)

app.secret_key = "resume_assistant_secret"
conn = sqlite3.connect("users.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT,
    email TEXT UNIQUE,
    password TEXT
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS history(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT,
    job_role TEXT,
    ats_score INTEGER,
    analysis_date TEXT
)
""")

conn.commit()


@app.route("/")
def index():
    return render_template("index.html")

@app.route("/about")
def about():
    return render_template("about.html")

@app.route("/contact")
def contact():
    return render_template("contact.html")

@app.route("/login")
def login():
    return render_template("login.html")

@app.route("/home")
def home():

    if "username" not in session:
        return redirect("/login")

    return render_template("home.html")

@app.route("/logout")
def logout():

    session.clear()

    return redirect("/")

@app.route("/dashboard")
def dashboard():
    if "username" not in session:
        return redirect("/login")
    username = session["username"]

    cursor.execute(
    "SELECT COUNT(*) FROM history WHERE username=?",
    (session["username"],)
)
    total = cursor.fetchone()[0]

    cursor.execute("SELECT MAX(ats_score) FROM history")
    highest = cursor.fetchone()[0]

    if highest is None:
        highest = 0

    cursor.execute("""
        SELECT analysis_date
        FROM history
        ORDER BY id DESC
        LIMIT 1
    """)

    last = cursor.fetchone()

    if last:
        last = last[0]
    else:
        last = "No Analysis"

    return render_template(
        "dashboard.html",
        username=username,
        total=total,
        highest=highest,
        last=last
    )

@app.route("/history")
def history():

    cursor.execute("""
    SELECT job_role, ats_score, analysis_date
    FROM history
    ORDER BY id DESC
    """)

    history = cursor.fetchall()

    return render_template(
        "history.html",
        history=history
    )


@app.route("/profile")
def profile():

    if "username" not in session:
        return redirect("/login")

    return render_template(
        "profile.html",
        username=session["username"],
        email=session["email"]
    )


@app.route("/register")
def register():
    return render_template("register.html")


@app.route("/register_user", methods=["POST"])
def register_user():
    username = request.form["username"]
    email = request.form["email"]
    password = request.form["password"]

    cursor.execute(
        "INSERT INTO users(username,email,password) VALUES(?,?,?)",
        (username, email, password)
    )

    conn.commit()
    return redirect("/")


@app.route("/login_user", methods=["POST"])
def login_user():
    email = request.form["email"]
    password = request.form["password"]

    cursor.execute(
        "SELECT * FROM users WHERE email=? AND password=?",
        (email, password)
    )

    user = cursor.fetchone()

    if user:
       session["username"] = user[1]  
       session["email"] = user[2]      

       return redirect(url_for("dashboard"))

    else:
       return "Invalid Email or Password"

@app.route("/analyze", methods=["POST"])
def analyze():

    if "username" not in session:
        return redirect("/login")

    resume = request.files["resume"]
    job_description = request.form["job_description"]
    job_role = request.form["job_role"]

    resume_text = ""

    with pdfplumber.open(resume) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                resume_text += text + "\n"

    # ---------------- Resume Sections ----------------

    resume_text_lower = resume_text.lower()

    sections = {
        "Education": "education" in resume_text_lower,
        "Skills": "skills" in resume_text_lower,
        "Projects": "project" in resume_text_lower,
        "Experience": "experience" in resume_text_lower,
        "Certifications": (
            "certification" in resume_text_lower
            or "certifications" in resume_text_lower
        ),
        "Achievements": (
            "achievement" in resume_text_lower
            or "achievements" in resume_text_lower
        )
    }

    missing_sections = []

    for section, present in sections.items():
        if not present:
            missing_sections.append(section)

    # ---------------- Resume Details ----------------

    lines = resume_text.split("\n")
    name = lines[0] if lines else "Not Found"

    email = re.findall(r'[\w\.-]+@[\w\.-]+', resume_text)
    phone = re.findall(r'\d{10}', resume_text)

    # ---------------- Skills ----------------

    skills = [
        "Python", "Java", "C", "C++", "HTML", "CSS",
        "JavaScript", "Flask", "SQL", "MySQL",
        "Machine Learning", "Pandas", "NumPy",
        "Scikit-learn", "Git", "MS Excel"
    ]

    resume_skills = [
        s for s in skills
        if s.lower() in resume_text.lower()
    ]

    jd_skills = [
        s for s in skills
        if s.lower() in job_description.lower()
    ]

    matched_skills = [
        s for s in resume_skills
        if s in jd_skills
    ]

    missing_skills = [
        s for s in jd_skills
        if s not in resume_skills
    ]

    # ---------------- Suggestions ----------------

    suggestions = []

    if missing_skills:
        suggestions.append(
            "Add the missing skills to improve your ATS score."
        )

    if len(resume_skills) < 5:
        suggestions.append(
            "Include more technical skills in your resume."
        )

    suggestions.append(
        "Add projects with measurable achievements."
    )

    suggestions.append(
        "Customize your resume for every job application."
    )

    suggestions.append(
        "Include GitHub and LinkedIn profile links."
    )

    # ---------------- ATS Score ----------------

    if jd_skills:
        match_percentage = int(
            (len(matched_skills) / len(jd_skills)) * 100
        )
    else:
        match_percentage = 0

    # ---------------- Rating ----------------

    if match_percentage >= 90:
        rating = "🌟 Excellent Resume"
        rating_color = "#28a745"

    elif match_percentage >= 75:
        rating = "✅ Good Resume"
        rating_color = "#007bff"

    elif match_percentage >= 60:
        rating = "👍 Average Resume"
        rating_color = "#ffc107"

    elif match_percentage >= 40:
        rating = "⚠ Needs Improvement"
        rating_color = "#fd7e14"

    else:
        rating = "❌ Poor"
        rating_color = "#dc3545"

    # ---------------- Save History ----------------

    analysis_date = datetime.now().strftime("%d-%m-%Y %H:%M")

    cursor.execute("""
        INSERT INTO history(username, job_role, ats_score, analysis_date)
        VALUES(?,?,?,?)
    """, (
        session["username"],
        job_role,
        match_percentage,
        analysis_date
    ))

    conn.commit()

    # ---------------- Save PDF Report ----------------

    session["report"] = {
        "name": name,
        "email": email[0] if email else "Not Found",
        "phone": phone[0] if phone else "Not Found",
        "job_role": job_role,
        "ats": match_percentage,
        "resume_skills": resume_skills,
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "suggestions": suggestions,
        "date": analysis_date
    }

    # ---------------- Result Page ----------------

    return render_template(
        "result.html",
        name=name,
        email=email[0] if email else "Not Found",
        phone=phone[0] if phone else "Not Found",
        found_skills=resume_skills,
        jd_skills=jd_skills,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        match_percentage=match_percentage,
        rating=rating,
        rating_color=rating_color,
        suggestions=suggestions,
        sections=sections,
        missing_sections=missing_sections
    )

@app.route("/download_report")
def download_report():

    report = session.get("report")

    if not report:
        return "No report found."

    doc = SimpleDocTemplate("Resume_Report.pdf")
    styles = getSampleStyleSheet()

    story = []

    story.append(Paragraph("<b>🤖 AI Resume Assistant</b>", styles["Heading1"]))
    story.append(Paragraph("<b>Resume Analysis Report</b>", styles["Heading2"]))
    story.append(Paragraph("<br/>", styles["Normal"]))

    story.append(Paragraph(f"<b>Name:</b> {report['name']}", styles["Normal"]))
    story.append(Paragraph(f"<b>Email:</b> {report['email']}", styles["Normal"]))
    story.append(Paragraph(f"<b>Phone:</b> {report['phone']}", styles["Normal"]))
    story.append(Paragraph(f"<b>Job Role:</b> {report['job_role']}", styles["Normal"]))
    story.append(Paragraph(f"<b>ATS Score:</b> {report['ats']}%", styles["Heading2"]))

    story.append(Paragraph("<br/><b>Resume Skills</b>", styles["Heading2"]))

    for skill in report["resume_skills"]:
        story.append(Paragraph("• " + skill, styles["Normal"]))

    story.append(Paragraph("<br/><b>Matched Skills</b>", styles["Heading2"]))

    for skill in report["matched_skills"]:
        story.append(Paragraph("✔ " + skill, styles["Normal"]))

    story.append(Paragraph("<br/><b>Missing Skills</b>", styles["Heading2"]))

    for skill in report["missing_skills"]:
        story.append(Paragraph("✘ " + skill, styles["Normal"]))

    story.append(Paragraph("<br/><b>AI Suggestions</b>", styles["Heading2"]))

    for suggestion in report["suggestions"]:
        story.append(Paragraph("• " + suggestion, styles["Normal"]))

    story.append(Paragraph("<br/>Generated by AI Resume Assistant", styles["Italic"]))
    story.append(Paragraph(report["date"], styles["Normal"]))

    doc.build(story)

    return send_file(
        "Resume_Report.pdf",
        as_attachment=True
    )
@app.route("/interview_questions")
def interview_questions():

    if "report" not in session:
        return redirect("/dashboard")

    job_role = session["report"]["job_role"]

    questions = {

        "Python Developer": [
            "Tell me about yourself.",
            "What is Python?",
            "Explain List vs Tuple.",
            "What are Python decorators?",
            "What is Flask?",
            "Explain OOP concepts.",
            "Difference between GET and POST?",
            "What is SQL JOIN?",
            "Explain Git workflow.",
            "Tell me about your projects."
        ],

        "Java Developer": [
            "What is JVM?",
            "Difference between JDK and JRE?",
            "Explain OOP concepts.",
            "What is Exception Handling?",
            "What is Spring Boot?",
            "Explain Collection Framework.",
            "What is Multithreading?",
            "Difference between Array and ArrayList?",
            "Explain JDBC.",
            "Tell me about your projects."
        ],

        "Data Analyst": [
            "What is SQL?",
            "Difference between INNER and LEFT JOIN?",
            "What is Pandas?",
            "Explain NumPy.",
            "What is Data Cleaning?",
            "What is Power BI?",
            "Difference between Excel and SQL?",
            "What is Machine Learning?",
            "Explain your project.",
            "Tell me about yourself."
        ]
    }

    interview_list = questions.get(
        job_role,
        [
                   "Tell me about yourself.",

        "Walk me through your resume.",

        "Explain your final year project.",

        "What technologies have you worked with?",

        "What are your strengths?",

        "What is one weakness you are trying to improve?",

        "Tell me about a challenge you faced in a project.",

        "How do you learn new technologies?",

        "How do you handle pressure or deadlines?",

        "Why do you want to join our company?",

        "Why should we hire you?",

        "Where do you see yourself in 5 years?",

        "What is your biggest achievement?",

        "Are you willing to relocate?",

        "Can you work in shifts if required?",

        "Do you prefer working individually or in a team?",

        "How do you solve a difficult problem?",

        "Explain any technical concept you know well.",

        "Do you have any internship experience?",

        "Do you have any questions for us?"
        ]
    )

    return render_template(
        "interview.html",
        job_role=job_role,
        questions=interview_list
    )
@app.route("/cover_letter")
def cover_letter():

    if "username" not in session:
        return redirect("/login")

    cover_letter = f"""
Dear Hiring Manager,

I am writing to express my interest in the {report['job_role']} position at your organization.

I recently completed my Bachelor of Technology and have developed strong technical skills through academic projects and continuous learning. My expertise includes Python, Java, HTML, CSS, JavaScript, SQL, Flask, and Machine Learning.

One of my key projects is an AI Resume Assistant that analyzes resumes, calculates ATS scores, identifies missing skills, generates interview questions, and creates professional reports. This project strengthened my programming, problem-solving, and web development skills.

I am a quick learner, a dedicated team player, and always eager to learn new technologies. I am confident that my technical knowledge and enthusiasm will enable me to contribute effectively to your organization.

Thank you for considering my application. I would appreciate the opportunity to discuss how my skills and passion align with your team's goals.

Sincerely,

{report['name']}
Email: {report['email']}
Phone: {report['phone']}
"""

    return render_template(
        "cover_letter.html",
        cover_letter=cover_letter
    )
if __name__ == "__main__":
    app.run(debug=True)