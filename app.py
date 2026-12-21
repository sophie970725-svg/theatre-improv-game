import os
import random
import threading
import uuid
from collections import OrderedDict

from flask import Flask, jsonify, request, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)
app.json.ensure_ascii = False  # 讓 JSON 直接輸出中文

# ==========================
# 即興小劇場：舞台大冒險（資料）
# ==========================
CHARACTER_CARDS = [
    "脾氣暴躁的導演", "緊張的新手演員", "神秘的魔術師", "愛哭的公主",
    "自信滿滿的主持人", "不會說謊的偵探", "非常忙碌的老師", "迷路的旅人",
    "愛幻想的小孩", "誇張的反派角色",
]
SCENE_CARDS = [
    "一段悲傷的告別", "第一次見到偶像", "發現自己中了大獎", "在陌生的地方迷路",
    "和朋友吵架後和好", "發現自己有超能力", "面對一場重要的面試",
    "遇到多年不見的朋友", "發現一個驚人的秘密", "在舞台上突然忘詞",
]
PROP_CARDS = [
    "一把雨傘", "一支麥克風", "一頂帽子", "一台手機", "一朵花",
    "一把椅子", "一面鏡子", "一個行李箱", "一支魔法棒", "一封信",
]
CHALLENGE_CARDS = [
    "不可以說話，只能用動作表達", "用開心的語氣說一句悲傷的話", "模仿機器人走路",
    "用三種不同情緒說同一句話", "假裝自己正在演一場偶像劇", "用誇張的表情表演驚訝",
    "用慢動作演出一個日常動作", "假裝自己正在接受採訪", "用很小聲的聲音演出憤怒",
    "即興創作一句戲劇台詞",
]

BOARD = [
    "起點", "角色卡", "星星獎勵", "情境卡",
    "道具卡", "即興挑戰", "角色卡", "星星獎勵",
    "情境卡", "道具卡", "失誤", "即興挑戰",
    "角色卡", "星星獎勵", "情境卡", "道具卡",
    "即興挑戰", "星星獎勵", "情境卡", "終點",
]
BOARD_SIZE = len(BOARD)

# 格子 -> (卡片類型名稱, 卡片池, 任務說明)
CARD_SPACES = {
    "角色卡": ("角色卡", CHARACTER_CARDS, "扮演角色，用角色的語氣說一句台詞。"),
    "情境卡": ("情境卡", SCENE_CARDS, "根據情境即興表演15～20秒。"),
    "道具卡": ("道具卡", PROP_CARDS, "不使用真正的道具，用動作讓大家猜出物品。"),
    "即興挑戰": ("挑戰卡", CHALLENGE_CARDS, "完成卡片上的特殊表演任務。"),
}

# ==========================
# 遊戲狀態（記憶體內）
# 注意：Render 請使用單一 worker（見 render.yaml），否則各 worker 狀態不共享
# ==========================
GAMES = OrderedDict()
MAX_GAMES = 300
LOCK = threading.Lock()


def new_game(names):
    return {
        "players": [
            {"name": n, "position": 0, "score": 0, "finish": False} for n in names
        ],
        "current": 0,
        "pending": None,  # 等待玩家回報「是否完成表演」
        "over": False,
        "finish_order": [],
        "log": ["遊戲開始！祝大家表演順利！"],
        "last_roll": None,
    }


def next_turn(game):
    n = len(game["players"])
    for _ in range(n):
        game["current"] = (game["current"] + 1) % n
        if not game["players"][game["current"]]["finish"]:
            return


def compute_winner(game):
    players = game["players"]
    top = max(p["score"] for p in players)
    winners = [p for p in players if p["score"] == top]
    if len(winners) == 1:
        return winners[0]["name"]
    # 同分時，以最先抵達終點者優先
    for name in game["finish_order"]:
        for p in winners:
            if p["name"] == name:
                return name
    return winners[0]["name"]


def public_state(game_id, game):
    return {
        "game_id": game_id,
        "board": BOARD,
        "players": game["players"],
        "current": game["current"],
        "pending": game["pending"],
        "over": game["over"],
        "last_roll": game["last_roll"],
        "log": game["log"][-30:],
        "winner": compute_winner(game) if game["over"] else None,
    }


def get_game(game_id):
    game = GAMES.get(game_id)
    if game is not None:
        GAMES.move_to_end(game_id)
    return game


# ==========================
# 路由
# ==========================
@app.get("/")
def index():
    return send_from_directory(BASE_DIR, "index.html")


@app.get("/healthz")
def healthz():
    return "ok"


@app.post("/api/start")
def api_start():
    data = request.get_json(silent=True) or {}
    names = data.get("names")
    if not isinstance(names, list) or not 2 <= len(names) <= 4:
        return jsonify(error="請輸入2～4位玩家！"), 400
    cleaned = []
    for i, n in enumerate(names):
        n = str(n).strip()[:12] or f"玩家{i + 1}"
        cleaned.append(n)
    game_id = uuid.uuid4().hex
    with LOCK:
        GAMES[game_id] = new_game(cleaned)
        while len(GAMES) > MAX_GAMES:
            GAMES.popitem(last=False)
        return jsonify(public_state(game_id, GAMES[game_id]))


@app.get("/api/state/<game_id>")
def api_state(game_id):
    with LOCK:
        game = get_game(game_id)
        if not game:
            return jsonify(error="找不到遊戲，請重新開始。"), 404
        return jsonify(public_state(game_id, game))


@app.post("/api/roll")
def api_roll():
    data = request.get_json(silent=True) or {}
    game_id = data.get("game_id")
    with LOCK:
        game = get_game(game_id)
        if not game:
            return jsonify(error="找不到遊戲，請重新開始。"), 404
        if game["over"]:
            return jsonify(error="遊戲已結束。"), 400
        if game["pending"]:
            return jsonify(error="請先回報表演結果！"), 400

        player = game["players"][game["current"]]
        dice = random.randint(1, 6)
        game["last_roll"] = dice
        player["position"] = min(BOARD_SIZE, player["position"] + dice)
        position = player["position"]
        space = BOARD[position - 1]
        log = game["log"]
        log.append(f"{player['name']} 擲出 {dice} 點，來到第 {position} 格：{space}")

        if space in CARD_SPACES:
            card_type, pool, instruction = CARD_SPACES[space]
            game["pending"] = {
                "player": player["name"],
                "card_type": card_type,
                "content": random.choice(pool),
                "instruction": instruction,
            }
            # 等待玩家回報，此時不換人
        else:
            if space == "星星獎勵":
                player["score"] += 1
                log.append("恭喜！獲得1顆星星！")
            elif space == "失誤":
                player["score"] = max(0, player["score"] - 1)
                log.append("表演失誤！扣除1顆星星。")
            elif space == "終點":
                player["score"] += 2
                player["finish"] = True
                game["finish_order"].append(player["name"])
                log.append(f"恭喜抵達終點！{player['name']} 額外獲得2顆星星！")
                game["over"] = True
            if not game["over"]:
                next_turn(game)

        return jsonify(public_state(game_id, game))


@app.post("/api/perform")
def api_perform():
    data = request.get_json(silent=True) or {}
    game_id = data.get("game_id")
    completed = bool(data.get("completed"))
    with LOCK:
        game = get_game(game_id)
        if not game:
            return jsonify(error="找不到遊戲，請重新開始。"), 404
        if not game["pending"]:
            return jsonify(error="目前沒有待完成的表演任務。"), 400

        player = game["players"][game["current"]]
        if completed:
            player["score"] += 2
            game["log"].append(f"{player['name']} 完成表演！獲得2顆星星！")
        else:
            game["log"].append(f"{player['name']} 這次沒有獲得分數。")
        game["pending"] = None
        next_turn(game)
        return jsonify(public_state(game_id, game))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
