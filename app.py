import json
import os
import urllib.error
import urllib.request
from pathlib import Path

import pymupdf
from flask import Flask, jsonify, render_template, request


# 创建 Flask 网站
app = Flask(__name__)


# app.py 所在的项目目录
PROJECT_DIR = Path(__file__).parent


def load_resume(resume_type):
    """根据岗位类型读取对应的 PDF 简历。"""

    # 岗位类型和 PDF 文件名的对应关系
    resume_files = {
        "data_analyst": "data_analyst.pdf",
        "python_engineer": "python_engineer.pdf",
        "data_operation": "data_operation.pdf"
    }

    # 根据岗位类型查找文件名
    file_name = resume_files.get(resume_type)

    if not file_name:
        raise ValueError(
            f"不存在这个简历类型：{resume_type}"
        )

    # 组合成 PDF 的完整路径
    pdf_path = (
        PROJECT_DIR
        / "resumes"
        / file_name
    )

    # 检查 PDF 是否存在
    if not pdf_path.exists():
        raise FileNotFoundError(
            f"没有找到 PDF 文件：{pdf_path}"
        )

    resume_text = ""

    # 打开 PDF 并逐页读取文字
    with pymupdf.open(pdf_path) as pdf:
        for page in pdf:
            resume_text += page.get_text()
            resume_text += "\n"

    # 没有文字时，可能是扫描图片
    if resume_text.strip() == "":
        raise ValueError(
            "PDF 没有提取到文字，可能是图片型 PDF"
        )

    # 只打印字符数量，不打印简历隐私内容
    print(
        f"成功读取 {file_name}，"
        f"字符数量：{len(resume_text)}"
    )

    return resume_text


def ask_deepseek(question, resume_type):
    """读取指定简历，并让 DeepSeek 根据简历回答。"""

    # 从 PyCharm 运行配置读取环境变量
    api_key = os.getenv("DEEPSEEK_API_KEY")

    model = os.getenv(
        "DEEPSEEK_MODEL",
        "deepseek-chat"
    )

    if not api_key:
        raise ValueError(
            "没有读取到 DEEPSEEK_API_KEY"
        )

    # 读取当前岗位对应的 PDF
    resume = load_resume(resume_type)

    # DeepSeek 接口地址
    url = "https://api.deepseek.com/chat/completions"

    # 发送给 DeepSeek 的数据
    payload = {
        "model": model,

        "messages": [
            {
                "role": "system",

                # 将 PDF 简历内容放入系统提示词
                "content": f"""
你是候选人姚飞的 AI 简历助手。

你只能依据下面提供的简历回答问题。

必须遵守以下规则：

1. 不允许使用网络知识回答。
2. 不允许把姚飞理解为同名演员或公众人物。
3. 不允许编造工作经历、项目、技能或数据。
4. 简历没有提到的信息，回答“简历中没有提到”。
5. 回答使用自然、简洁的中文。
6. 尽量引用简历中的经历或项目作为依据。

下面是姚飞的当前岗位简历：

---------------- 简历开始 ----------------

{resume}

---------------- 简历结束 ----------------
"""
            },
            {
                "role": "user",
                "content": question
            }
        ],

        "stream": False
    }

    # 创建 HTTP 请求
    deepseek_request = urllib.request.Request(
        url=url,

        data=json.dumps(
            payload,
            ensure_ascii=False
        ).encode("utf-8"),

        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}"
        },

        method="POST"
    )

    # 发送请求
    with urllib.request.urlopen(
        deepseek_request,
        timeout=60
    ) as response:

        result = json.loads(
            response.read().decode("utf-8")
        )

    # 提取 DeepSeek 的文字回答
    answer = (
        result["choices"][0]
        ["message"]["content"]
    )

    return answer


@app.route("/")
def home():
    """返回网站首页。"""

    return render_template("index.html")


@app.route("/api/chat", methods=["POST"])
def chat():
    """接收网页问题，读取简历并调用 DeepSeek。"""

    # 接收前端发送的 JSON
    data = request.get_json(
        silent=True
    ) or {}

    # 获取用户问题
    question = str(
        data.get("question", "")
    ).strip()

    # 获取用户选择的岗位
    # 当前前端没有发送时，默认使用数据分析师简历
    resume_type = str(
        data.get(
            "resume_type",
            "data_analyst"
        )
    ).strip()

    if question == "":
        return jsonify({
            "error": "请输入问题"
        }), 400

    try:
        # 调用 DeepSeek
        answer = ask_deepseek(
            question,
            resume_type
        )

        # 返回给前端
        return jsonify({
            "answer": answer,
            "resume_type": resume_type
        })

    except urllib.error.HTTPError as error:
        # 读取 DeepSeek 返回的详细错误
        error_detail = error.read().decode(
            "utf-8",
            errors="replace"
        )

        print("DeepSeek API 详细错误：")
        print(error_detail)

        return jsonify({
            "error": (
                f"DeepSeek API 请求失败，"
                f"状态码：{error.code}"
            )
        }), error.code

    except urllib.error.URLError as error:
        print("网络连接错误：", error)

        return jsonify({
            "error": "无法连接 DeepSeek，请检查网络"
        }), 502

    except FileNotFoundError as error:
        print("文件错误：", error)

        return jsonify({
            "error": str(error)
        }), 500

    except ValueError as error:
        print("数据错误：", error)

        return jsonify({
            "error": str(error)
        }), 400

    except Exception as error:
        print("其他错误：", error)

        return jsonify({
            "error": "服务器发生未知错误"
        }), 500


if __name__ == "__main__":
    # 只检查密钥是否存在，不打印真实密钥
    if os.getenv("DEEPSEEK_API_KEY"):
        print("DeepSeek API Key 已配置")
    else:
        print("DeepSeek API Key 未配置")
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False
    )