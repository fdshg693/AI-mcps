# `static/` — クイズ UI

ビルドステップはない。SSE 接続、回答送信、単語保存。ゲート中は、クエリの一時キーが一致するときだけパスワード欄を出し、送信は `/api/quizzes/{slug}/submit` に向ける。パスワードは `/api/quizzes/{slug}/unlock` へ送り、サーバーがその slug の所有者のパスワードとだけ照合する。ログイン画面は無い。`/` と `/q/{slug}` は同じ静的ファイルを使い、スラッグページは `/api/quizzes/{slug}` だけを読む。

- `quiz.html` / `quiz.css` / `quiz.js`
