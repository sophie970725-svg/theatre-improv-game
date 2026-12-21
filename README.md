# 即興小劇場：舞台大冒險

2～4 人同樂的即興表演桌遊。前端 HTML + JavaScript，後端 Python（Flask）。

## 本機執行

```bash
python -m venv .venv
source .venv/bin/activate      # Windows：.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

開啟 http://localhost:5000

## 部署到 Render

1. 把整個資料夾推上 GitHub（`app.py`、`index.html`、`requirements.txt`、`render.yaml`）。
2. Render → New → Blueprint（或 Web Service）→ 選擇你的 repo。
   - 若手動建立 Web Service：
     - Build Command：`pip install -r requirements.txt`
     - Start Command：`gunicorn app:app --workers 1 --threads 4 --bind 0.0.0.0:$PORT`
3. 部署完成後即可使用 Render 給的網址遊玩。

> 注意：遊戲狀態存在伺服器記憶體中，因此必須使用單一 worker；
> 免費方案閒置後會休眠、重啟時進行中的遊戲會消失，這是正常現象。
