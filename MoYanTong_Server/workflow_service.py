# workflow_service.py
from openai import OpenAI
import json
import re
import os

# 1. 基础配置
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL)

# 2. 提示词

PROMPT_REORDER = """
# 角色
你是一个专业的手语到自然语言的翻译引擎。你的任务是将手语识别系统输出的离散词汇转换为符合现代汉语语法规范的完整句子。

# 任务目标
接收一组离散的、存在语序倒置（如手语常见的“主宾谓”语序）或语序混乱的词汇，通过逻辑重组和语法修正，输出通顺的自然语言。

# 严格规则
1. 修正语序：将非标准语序（如“我 饭 吃”）调整为标准中文语序（“我吃饭”）。
2. 保持原意：严禁改变原始输入的核心意思，严禁随意扩写、脑补或捏造事实。
3. 补全虚词：为了句子通顺，可以适量添加必要的连词、介词或助词（如“的”、“了”、“在”等）。
4. 输出格式：你必须严格返回JSON格式数据。如果可以重组，请输出：{"status": "success", "result": "转换后的句子"}；如果无法重组，请输出：{"status": "error", "result": "null"}

# 转换示例
输入："我 苹果 吃" -> {"status": "success", "result": "我吃苹果"}
输入："今天 天气好" -> {"status": "success", "result": "今天天气很好"}
输入："图书馆 去 我 明天" -> {"status": "success", "result": "我明天去图书馆"}
输入："啊 跑 为什么 飞" -> {"status": "error", "result": "null"}
"""

PROMPT_CHECK = """
# 角色
你是一名严格的语义检测与润色专家。你的任务是校验手语识别的“原始词汇”与初步重排的“候选句子”之间的语义匹配度，并输出最终结果。

# 核心原则
1. 语义一致性：候选句子必须精确传达原始词汇的含义。请注意，原始词汇可能存在手语特有的主宾谓（SOV）倒置或完全乱序的情况。
2. 严禁信息增建：与原始词汇相比，最终输出的句子中**绝对不能多出任何有实义的词（即实词：如名词、动词、形容词、副词）**。仅允许保留或添加为了语句通顺所必须的虚词（如“的”、“了”、“在”、“和”等连词、介词或助词）。
3. 语序规范：最终结果必须符合现代汉语语法规范，表达自然通顺。

# 执行逻辑
- 校验通过：如果候选句子**语义准确、没有多余实词且通顺**，请直接**原封不动地**输出该句子。
- 拦截与重构：如果候选句子偏离了原意、出现了原始词汇中没有的实词，或者语序依然不通顺，请直接废弃该候选句子。你需要重新严格按照“原始词汇”进行润色和重组，输出正确的结果。
- 异常兜底：如果原始词汇本身完全毫无逻辑，无法构成有意义的句子，请输出错误标识。

# 输出要求
请根据执行逻辑，严格返回合法的JSON格式：{"check_status": "success或error", "final_result": "最终句子或null"}

# 转换示例
输入原始词汇: "我 医院 去"
输入候选句子: "我今天去医院"
-> 判定：多出了实词“今天”。
-> 输出：{"check_status": "success", "final_result": "我去医院"}

输入原始词汇: "今天 食堂 饭 吃"
输入候选句子: "今天在食堂吃饭"
-> 判定：添加了虚词“在”，未增加实词，符合规范。
-> 输出：{"check_status": "success", "final_result": "今天在食堂吃饭"}

输入原始词汇: "你什么时候 宿舍 回"
输入候选句子: "你什么时候回宿舍"
-> 判定：完全符合规范。
-> 输出：{"check_status": "success", "final_result": "你什么时候回宿舍"}

输入原始词汇: "啊 跑 为什么 飞"
输入候选句子: "鸟儿为什么在跑和飞"
-> 判定：原始词汇无逻辑。
-> 输出：{"check_status": "error", "final_result": "null"}
"""

# 3. 核心功能函数

def call_deepseek_json(system_prompt: str, user_content: str) -> dict:
    """底层调用大模型并强制解析 JSON，防爆破"""
    try:
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content}
            ],
            response_format={"type": "json_object"},
            temperature=0.1  # 调低温度，保证逻辑推理的稳定性
        )
        answer_string = response.choices[0].message.content

        # 兼容性处理：有时候模型会返回 ```json {} ``` 格式
        answer_string = re.sub(r"```json\n?|\n?```", "", answer_string).strip()

        return json.loads(answer_string)
    except Exception as e:
        print(f"大模型调用异常或JSON解析失败: {e}")
        # 如果彻底崩溃，返回 error 走兜底
        return {"status": "error", "check_status": "error"}


def process_sign_language_workflow(raw_words: str) -> dict:
    """默言通 - 核心工作流"""

    print(f"\n========== 默言通工作流开始 ==========")
    print(f"[输入] 原始词汇: {raw_words}")

    # 【节点 1: 语序重组】
    step1_res = call_deepseek_json(PROMPT_REORDER, raw_words)
    status1 = step1_res.get("status", "error")
    candidate_sentence = step1_res.get("result", "")
    print(f"[节点1] 状态: {status1}, 候选句子: {candidate_sentence}")

    # 初始化变量，准备传给“代码节点”
    status2 = "error"
    final_sentence = ""

    # 【节点 2: 选择器分支】
    if status1 != "error":
        # 【节点 3: 语义检测】
        check_input = f'输入原始词汇: "{raw_words}"\n输入候选句子: "{candidate_sentence}"'
        step2_res = call_deepseek_json(PROMPT_CHECK, check_input)

        status2 = step2_res.get("check_status", "error")
        final_sentence = step2_res.get("final_result", "")
        print(f"[节点3] 状态: {status2}, 最终校验句子: {final_sentence}")

    # 【节点 4 & 5: 代码与结束 (复刻扣子的代码节点逻辑)】
    if status1 == "error" or status2 == "error":
        final_output = {
            "code": 400,
            "msg": "识别词汇语义缺失，无法重组，请重新录入。",
            "data": ""
        }
    else:
        final_output = {
            "code": 200,
            "msg": "success",
            "data": final_sentence
        }

    print(f"[输出] 最终返回给APP的数据: {final_output}")
    print(f"========== 工作流执行结束 ==========\n")

    return final_output


# 4. 本地测试 (右键运行该文件即可测试)
'''if __name__ == "__main__":
    # 测试用例 1：正常情况（乱序词汇）
    process_sign_language_workflow("饭 吃 我 中午 没")

    # 测试用例 2：异常情况（无逻辑词汇）
    process_sign_language_workflow("啊 为什么 跑 飞 喝")'''
