from fastapi import FastAPI

from routes import accounts, webhooks

app = FastAPI()

app.include_router(webhooks.router)
app.include_router(accounts.router)


@app.get("/")
async def hello_precoro():
    return {"message": "Hello, Precoro!"}
