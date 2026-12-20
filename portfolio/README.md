# Haniyeh Raji — portfolio

A plain HTML, CSS and JavaScript site. No build step and no npm.

```
portfolio/
├── index.html        Home: about me, CV, selected work, contact
├── projects.html     All projects
├── marketlens.html   The MarketLens chatbot
├── css/styles.css    All the styling (colours are at the top)
├── js/main.js        Footer year + MarketLens chat
└── assets/           Photo and CV PDF
```

## See it on your computer
1. Open the `portfolio` folder in VS Code.
2. Install the **Live Server** extension (by Ritwick Dey).
3. Right-click `index.html` → **Open with Live Server**.

## The chatbot
The chat needs the MarketLens backend. From the MarketLens project folder, run
`python -m uvicorn marketlens.api:app --port 8000` and open http://localhost:8000/marketlens.html.
(Live Server shows the pages, but the chat cannot answer there.)
The backend address is `MARKETLENS_API_URL` at the top of `js/main.js`.
It sends `{ "question": "..." }` and expects `{ "answer": "...", "sources": ["..."] }` back.

## Put it online (free)
GitHub Pages, Netlify or Firebase Hosting can all host this folder as it is.
