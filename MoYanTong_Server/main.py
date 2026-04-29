# main.py
from fastapi import FastAPI
from pydantic import BaseModel
from workflow_service import process_sign_language_workflow

app = FastAPI()


# 定义接收安卓端的数据格式
class SignRequest(BaseModel):
    raw_words: str  # 这里和安卓端发送的 JSON 键名必须完全一致


@app.post("/api/translate")
async def translate_sign_language(request: SignRequest):
    print(f"\n[HTTP请求到达] 收到安卓端原始数据: {request.raw_words}")

    # 调用拆分出去的工作流逻辑
    result = process_sign_language_workflow(request.raw_words)

    # 结果已经由 workflow_service 按照约定的 code/msg/data 格式打包好了，直接返回
    return result