from flask import Flask, render_template, request, redirect, url_for
from flask_socketio import SocketIO, join_room, emit
import random, json, os

app = Flask(__name__)
socketio = SocketIO(app, cors_allowed_origins="*")

# =========================
# GLOBAL STATE
# =========================
rooms = {}
game_state = {}
QUESTION_FILE = "questions.json"
quiz_sequence = []

# =========================
# LOAD QUESTIONS
# =========================
def load_questions():
    if not os.path.exists(QUESTION_FILE):
        return []
    try:
        with open(QUESTION_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return []

# =========================
# BUILD QUIZ (15 Q)
# =========================
def build_quiz():
    global quiz_sequence

    q = load_questions()

    easy, med, hard, clinical = [], [], [], []

    for x in q:
        lvl = x.get("difficulty", "").lower()

        if lvl == "easy":
            easy.append(x)
        elif lvl == "moderate":
            med.append(x)
        elif lvl == "hard":
            hard.append(x)
        elif lvl == "clinical":
            clinical.append(x)

    quiz_sequence = []

    quiz_sequence += random.sample(easy, min(5, len(easy)))
    quiz_sequence += random.sample(med, min(5, len(med)))
    quiz_sequence += random.sample(hard, min(5, len(hard)))

    random.shuffle(quiz_sequence)
    quiz_sequence = quiz_sequence[:15]

# =========================
# HOME
# =========================
@app.route("/")
def home():
    return render_template("index.html")

# =========================
# HOST
# =========================
@app.route("/host")
def host():
    room = str(random.randint(1000, 9999))
    rooms[room] = []
    game_state[room] = {"index": 0, "answers": set()}
    return render_template("host.html", room=room)

# =========================
# JOIN
# =========================
@app.route("/join", methods=["GET", "POST"])
def join():
    if request.method == "POST":
        name = request.form["name"]
        room = request.form["room"]

        if room not in rooms:
            return "Invalid Room"

        return redirect(url_for("lobby", room=room, name=name))

    return render_template("join.html")

# =========================
# LOBBY
# =========================
@app.route("/lobby/<room>/<name>")
def lobby(room, name):
    return render_template("lobby.html", room=room, name=name, players=rooms.get(room, []))

# =========================
# ADD QUESTIONS (FIXED)
# =========================
@app.route("/add_questions", methods=["GET", "POST"])
def add_questions():

    questions = load_questions()

    stats = {
        "easy": 0,
        "moderate": 0,
        "hard": 0,
        "clinical": 0
    }

    for q in questions:
        d = q.get("difficulty", "").lower()
        if d in stats:
            stats[d] += 1

    if request.method == "POST":

        # CLEAR DATABASE
        if request.form.get("clear") == "true":
            with open(QUESTION_FILE, "w") as f:
                json.dump([], f)
            return redirect("/add_questions")

        new_q = {
            "question": request.form["question"],
            "A": request.form["A"],
            "B": request.form["B"],
            "C": request.form["C"],
            "D": request.form["D"],
            "correct": request.form["correct"],
            "difficulty": request.form["difficulty"].lower()
        }

        questions.append(new_q)

        with open(QUESTION_FILE, "w") as f:
            json.dump(questions, f, indent=4)

        return redirect("/add_questions")

    return render_template("add_questions.html", stats=stats)

# =========================
# QUIZ PAGE
# =========================
@app.route("/quiz/<room>")
def quiz(room):

    if room not in game_state:
        return "Room not found"

    if len(load_questions()) == 0:
        return "No questions available"

    if len(quiz_sequence) == 0:
        build_quiz()

    idx = game_state[room]["index"]

    if idx >= len(quiz_sequence):
        return "Quiz Finished"

    return render_template(
        "quiz.html",
        question=quiz_sequence[idx],
        number=idx + 1,
        total=15,
        room=room
    )

# =========================
# SOCKET EVENTS
# =========================
@socketio.on("join_room")
def join_socket(data):
    name = data["name"]
    room = data["room"]

    join_room(room)

    if room not in rooms:
        rooms[room] = []

    if name not in [p["name"] for p in rooms[room]]:
        rooms[room].append({"name": name, "score": 0})

    emit("leaderboard", rooms[room], to=room)

# START QUIZ
@socketio.on("start_quiz")
def start_quiz(data):
    room = data["room"]

    if len(load_questions()) == 0:
        emit("error", {"msg": "No questions found"}, to=room)
        return

    if len(quiz_sequence) == 0:
        build_quiz()

    game_state[room]["index"] = 0
    game_state[room]["answers"] = set()

    emit("new_question", {
        "question": quiz_sequence[0],
        "index": 0
    }, to=room)

# ANSWER
@socketio.on("answer_result")
def answer(data):
    room = data["room"]
    name = data["name"]
    score = data["score"]

    if room not in rooms:
        return

    for p in rooms[room]:
        if p["name"] == name:
            p["score"] += score

    game_state[room]["answers"].add(name)

    emit("leaderboard", rooms[room], to=room)

# =========================
# RUN
# =========================
if __name__ == "__main__":
    socketio.run(app, host="127.0.0.1", port=5000, debug=True)