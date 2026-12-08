from fastapi import FastAPI

app = FastAPI()


@app.get("/")
async def hello_precoro():
    return {"message": "Hello, Precoro!"}
