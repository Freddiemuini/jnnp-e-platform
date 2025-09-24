from flask import Flask, request, jsonify
from flask_cors import CORS
from functools import wraps
from flask_sqlalchemy import SQLAlchemy
import uuid

app = Flask(__name__)
CORS(app)

# --- DATABASE CONFIG ---
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///jnp.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# --- MODELS ---
class User(db.Model):
    id = db.Column(db.String(36), primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(20), nullable=False)

class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text)
    lecturer_id = db.Column(db.String(36), db.ForeignKey('user.id'), nullable=False)

class Enrollment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey('user.id'), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'), nullable=False)

class Material(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'), nullable=False)
    title = db.Column(db.String(120), nullable=False)
    link = db.Column(db.String(255), nullable=False)

class Quiz(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'), nullable=False)
    question = db.Column(db.Text, nullable=False)
    options = db.Column(db.Text, nullable=False)  # Comma separated
    answer = db.Column(db.String(255), nullable=False)

class Submission(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.String(36), db.ForeignKey('user.id'), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'), nullable=False)
    assignment_link = db.Column(db.String(255))
    grade = db.Column(db.String(20))
    feedback = db.Column(db.Text)

# --- UTILS ---
def generate_token(user):
    return f"token-{user.id}"

def get_user_from_token(token):
    if not token or not token.startswith("token-"):
        return None
    user_id = token.replace("token-", "")
    return User.query.filter_by(id=user_id).first()

def login_required(role=None):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            auth = request.headers.get("Authorization", "")
            token = auth.replace("Bearer ", "")
            user = get_user_from_token(token)
            if not user:
                return jsonify({"msg": "Unauthorized"}), 401
            if role and user.role != role:
                return jsonify({"msg": "Forbidden"}), 403
            request.user = user
            return f(*args, **kwargs)
        return wrapper
    return decorator

# --- ROUTES ---


    return jsonify({"msg": "Database initialized."})

@app.route("/auth/register", methods=["POST"])
def register():
    data = request.json
    if not all(k in data for k in ("name", "email", "password", "role")):
        return jsonify({"msg": "Missing fields"}), 400
    if User.query.filter_by(email=data["email"]).first():
        return jsonify({"msg": "Email already exists"}), 400
    user = User(
        id=str(uuid.uuid4()),
        name=data["name"],
        email=data["email"],
        password=data["password"],
        role=data["role"]
    )
    db.session.add(user)
    db.session.commit()
    return jsonify({"msg": "Registered successfully"}), 201

@app.route("/auth/login", methods=["POST"])
def login():
    data = request.json
    user = User.query.filter_by(email=data.get("email"), password=data.get("password")).first()
    if not user:
        return jsonify({"msg": "Invalid credentials"}), 401
    token = generate_token(user)
    return jsonify({
        "access_token": token,
        "user": {"id": user.id, "name": user.name, "email": user.email, "role": user.role}
    })

@app.route("/courses", methods=["GET"])
def get_courses():
    courses = Course.query.all()
    return jsonify([
        {"id": c.id, "title": c.title, "description": c.description}
        for c in courses
    ])

@app.route("/courses", methods=["POST"])
@login_required(role="lecturer")
def create_course():
    data = request.json
    if not data.get("title"):
        return jsonify({"msg": "Title required"}), 400
    course = Course(
        title=data["title"],
        description=data.get("description", ""),
        lecturer_id=request.user.id
    )
    db.session.add(course)
    db.session.commit()
    return jsonify({"id": course.id, "title": course.title, "description": course.description}), 201

@app.route("/courses/<int:course_id>/enroll", methods=["POST"])
@login_required(role="student")
def enroll_course(course_id):
    course = Course.query.get(course_id)
    if not course:
        return jsonify({"msg": "Course not found"}), 404
    if Enrollment.query.filter_by(user_id=request.user.id, course_id=course_id).first():
        return jsonify({"msg": "Already enrolled"}), 400
    enrollment = Enrollment(user_id=request.user.id, course_id=course_id)
    db.session.add(enrollment)
    db.session.commit()
    return jsonify({"msg": "Enrolled"}), 200

@app.route("/courses/<int:course_id>/submit", methods=["POST"])
@login_required(role="student")
def submit_assignment(course_id):
    data = request.json
    if not data.get("assignment_link"):
        return jsonify({"msg": "Assignment link required"}), 400
    enrollment = Enrollment.query.filter_by(user_id=request.user.id, course_id=course_id).first()
    if not enrollment:
        return jsonify({"msg": "Not enrolled"}), 400
    sub = Submission.query.filter_by(student_id=request.user.id, course_id=course_id).first()
    if sub:
        sub.assignment_link = data["assignment_link"]
    else:
        sub = Submission(
            student_id=request.user.id,
            course_id=course_id,
            assignment_link=data["assignment_link"]
        )
        db.session.add(sub)
    db.session.commit()
    return jsonify({"msg": "Submitted"}), 200

@app.route("/student/assignments", methods=["GET"])
@login_required(role="student")
def student_assignments():
    user_id = request.user.id
    enrollments = Enrollment.query.filter_by(user_id=user_id).all()
    result = []
    for e in enrollments:
        course = Course.query.get(e.course_id)
        sub = Submission.query.filter_by(student_id=user_id, course_id=e.course_id).first()
        result.append({
            "course_id": e.course_id,
            "course_title": course.title if course else "",
            "assignment_link": sub.assignment_link if sub else None,
            "grade": sub.grade if sub else None,
            "feedback": sub.feedback if sub else None
        })
    return jsonify(result)

@app.route("/lecturer/students", methods=["GET"])
@login_required(role="lecturer")
def lecturer_students():
    lecturer_courses = Course.query.filter_by(lecturer_id=request.user.id).all()
    lecturer_course_ids = [c.id for c in lecturer_courses]
    if not lecturer_course_ids:
        return jsonify([])
    submissions = Submission.query.filter(Submission.course_id.in_(lecturer_course_ids)).all()
    result = []
    for s in submissions:
        student = User.query.get(s.student_id)
        course = Course.query.get(s.course_id)
        result.append({
            "id": s.id,
            "student_name": student.name if student else "",
            "course_title": course.title if course else "",
            "assignment_link": s.assignment_link,
            "grade": s.grade,
            "feedback": s.feedback,
            "course_id": s.course_id
        })
    return jsonify(result)

@app.route("/lecturer/grade/<int:submission_id>", methods=["POST"])
@login_required(role="lecturer")
def grade_submission(submission_id):
    data = request.json
    sub = Submission.query.get(submission_id)
    if not sub:
        return jsonify({"msg": "Submission not found"}), 404
    course = Course.query.get(sub.course_id)
    if not course or course.lecturer_id != request.user.id:
        return jsonify({"msg": "Forbidden"}), 403
    sub.grade = data.get("grade")
    sub.feedback = data.get("feedback")
    db.session.commit()
    return jsonify({"msg": "Graded"}), 200

@app.route("/lecturer/materials", methods=["POST"])
@login_required(role="lecturer")
def upload_material():
    data = request.json
    if not all(k in data for k in ("course_id", "title", "link")):
        return jsonify({"msg": "Missing fields"}), 400
    course = Course.query.filter_by(id=int(data["course_id"]), lecturer_id=request.user.id).first()
    if not course:
        return jsonify({"msg": "Course not found or forbidden"}), 404
    material = Material(
        course_id=int(data["course_id"]),
        title=data["title"],
        link=data["link"]
    )
    db.session.add(material)
    db.session.commit()
    return jsonify({"id": material.id, "course_id": material.course_id, "title": material.title, "link": material.link}), 201

@app.route("/lecturer/quizzes", methods=["POST"])
@login_required(role="lecturer")
def create_quiz():
    data = request.json
    if not all(k in data for k in ("course_id", "question", "options", "answer")):
        return jsonify({"msg": "Missing fields"}), 400
    course = Course.query.filter_by(id=int(data["course_id"]), lecturer_id=request.user.id).first()
    if not course:
        return jsonify({"msg": "Course not found or forbidden"}), 404
    quiz = Quiz(
        course_id=int(data["course_id"]),
        question=data["question"],
        options=data["options"],  # Store as comma separated string
        answer=data["answer"]
    )
    db.session.add(quiz)
    db.session.commit()
    return jsonify({
        "id": quiz.id,
        "course_id": quiz.course_id,
        "question": quiz.question,
        "options": quiz.options,
        "answer": quiz.answer
    }), 201

if __name__ == "__main__":
    # Ensure DB is created before running
    with app.app_context():
        db.create_all()
    app.run(debug=True)