FROM node:24-bookworm-slim
WORKDIR /app
COPY --chmod=644 course.json questions.json db.mjs bot.mjs quiz.mjs awards.mjs admin.mjs main.mjs ./
COPY test/ ./test/
RUN node --test test/bot.test.mjs test/daily.test.mjs && node -e "import('./db.mjs').then(m=>m.open(':memory:').db.close())"
USER node
CMD ["node","main.mjs"]
