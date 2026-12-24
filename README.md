<p align="center">
  <img src="./docs/images/banner.png" alt="智能答题助手 AnswerAssistant" width="100%" />
</p>

# 智能答题助手使用说明手册

[![CI](https://github.com/amxsky-dev/AnswerAssistant/actions/workflows/ci.yml/badge.svg)](https://github.com/amxsky-dev/AnswerAssistant/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)

## 1. 项目简介
“智能答题助手”是一个基于 Flask 框架和 AI 大模型构建的智能学习系统。它结合了本地 NLP 向量检索（SentenceTransformer）与云端大语言模型（阿里百炼 DashScope），支持题库的高效搜索、智能解答分析、以及包括语数外等多学科功能。

### 核心功能全景
![核心功能模块全景图](./docs/images/features.png)

### 系统架构与混合检索流程
![系统架构与多级混合检索流程图](./docs/images/architecture.png)

### 实机配图（本地运行实拍）
以下截图均来自 `http://127.0.0.1:5000` 实机运行页面，展示核心功能的真实交互效果：

| 首页 · 智能搜题入口 | 实战搜题 · 混合检索与答案生成 |
|---|---|
| ![首页实机截图](./docs/images/screenshot-home.png) | ![搜题结果实机截图](./docs/images/screenshot-answer.png) |

| 作文智能批改 · 评分与改进建议 | 知识库中心 · 公式检索与 LaTeX 渲染 |
|---|---|
| ![作文批改实机截图](./docs/images/screenshot-essay.png) | ![公式手册实机截图](./docs/images/screenshot-formulas.png) |

| 智能模拟考试 · 个性化组卷 | 科学计算器 |
|---|---|
| ![模拟考试实机截图](./docs/images/screenshot-simulation.png) | ![计算器实机截图](./docs/images/screenshot-calculator.png) |

---

## 2. 环境要求
在开始运行项目前，请确保您的计算机已经安装了以下软件：
- **Python 3.10+** (建议使用虚拟环境)
- **Node.js** (用于前端 JS/CSS 的混淆与打包)
- **Git** (用于版本控制)
- **Cloudflared** (可选，用于外网穿透部署；项目内已包含启动脚本，但 `cloudflared.exe` 需自行从 Cloudflare 官网下载)
- *推荐：如果需要 GPU 加速，请确保已经安装 NVIDIA 显卡驱动及对应的 CUDA 环境。*
---

## 3. 安装与配置步骤

### 3.1 填写项目配置文件
在正式安装运行环境前，请先确保项目根目录下的各个配置文件已填写完毕：

1. **填写 `.env` 内容（环境变量）**：
   - 仓库中提供的是模板 `.env.example`。首次部署请先复制一份并命名为 `.env`：
     ```bash
     # Windows
     copy .env.example .env
     # Linux / Mac
     cp .env.example .env
     ```
   - `DASHSCOPE_API_KEY`（**必填**）: 填入大模型 API Key，不填则 AI 答题、作文批改、视觉搜题等功能全部不可用。
   - `LLM_BASE_URL` / `LLM_MODEL`（可选）: 兼容 OpenAI `/v1/chat/completions` 协议的接口地址与模型名，默认使用阿里云百炼（`https://dashscope.aliyuncs.com/compatible-mode/v1`、`qwen3.6-flash`）；接入第三方 OpenAI 兼容模型时在此配置即可，`.env` 中的值优先于系统环境变量。
   - `CF_TURNSTILE_SITE_KEY` / `CF_TURNSTILE_SECRET_KEY`: 填入 Cloudflare 验证码相关的密钥（可选，留空则不使用验证码）。
   - `MAIL_USERNAME` / `MAIL_PASSWORD`: 填入用于发送验证码的邮箱及 SMTP 授权码（可选，不使用注册验证/找回密码可留空）。
   - ⚠️ `.env` 内含密钥，已被 `.gitignore` 忽略，**千万不要提交到仓库**。

2. **填写 `config.yml` 内容（【可选操作】外网域名与穿透配置）**：
   - **注意**：如果你只需在本地电脑上自己使用，**请直接跳过此步骤**。
   - 本项目支持采用 **Cloudflare Tunnel (内网穿透)** 部署，不需要公网 IP 服务器即可对外提供服务。
   - 如果你需要绑定自己的域名让外网访问，请填写此文件：
     - 修改 `tunnel` 为你的 Cloudflare Tunnel ID。
     - 修改 `credentials-file` 为你的本地凭据文件路径（.json）。
     - 修改 `ingress` 下的 `hostname` 字段为你个人的真实域名（例如：`xxx.com`）。

3. **填写 `package.json` 内容（前端依赖与项目信息）**：
   - 这是 Node.js 前端构建依赖的声明文件。
   - 将package.json文件中的 `your-username` 替换为你真实的 GitHub 用户名后，保存到项目根目录（注意：`dependencies` 里的库名千万不要改动）

### 3.2 准备运行环境与构建代码
配置文件准备就绪后，开始安装核心依赖并构建代码：

1. **配置 Python 后端环境**
   创建一个虚拟环境并激活，然后安装核心依赖：
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
   *(注意：如果首次启动运行，系统会自动从 HuggingFace 下载 NLP 离线模型，保存在项目根目录下的 `model_cache_qwen` 文件夹中)*

2. **配置前端代码加密与压缩环境 (Node.js)**
   为了保护前端核心逻辑并加快网页加载速度，项目加入了前端代码构建机制：
   - 首先，安装打包工具依赖：
     ```bash
     npm install
     ```
     *(执行该命令后，`npm` 会自动读取项目根目录下的配置文件 `package.json`，并根据其中的记录，将所需的构建工具全部自动下载安装到 `node_modules` 文件夹中。)*
   - 工具安装完毕后，执行以下命令进行一键构建：
     ```bash
     npm run build
     ```
   - **作用说明**：上述构建命令会自动读取 `app/static/js` 和 `css` 中的可读源码，经过高强度混淆和压缩后，将成品统一输出到 `dist` 文件夹供网页实际调用。
   - ⚠️ **开发注意事项**：未来每次当你修改了原始的 JS 或 CSS 代码后，都**必须重新执行一次 `npm run build`**，刷新浏览器后新代码才会生效。

3. **【重要】从仓库克隆后必须知道的事**
   以下目录/文件属于**可下载或可生成资源，未纳入 Git 仓库**，需按上述步骤在本地生成，请勿在仓库中寻找：
   | 资源 | 说明 | 如何获得 |
   |---|---|---|
   | `.env` | 密钥配置 | 复制 `.env.example` 后填写（见 3.1） |
   | `app/static/dist/` | 混淆压缩后的前端代码 | 执行 `npm install && npm run build` 生成 |
   | `.venv/` | Python 虚拟环境 | 执行 `python -m venv .venv` 创建 |
   | `node_modules/` | Node 依赖 | 执行 `npm install` 安装 |
   | `model_cache_qwen/` | NLP 离线模型（约数 GB） | 首次启动时自动从 HuggingFace 下载 |
   | `cloudflared.exe` | 内网穿透工具 | 仅外网部署需要，请自行从 Cloudflare 官网下载 |
   | `config.yml` | 穿透域名配置 | 仅外网部署需要，自行创建（见 3.1 第 2 点） |
   - ⚠️ **生产部署务必先构建**：`serve.py`（生产入口）以非调试模式运行，页面加载的是 `dist` 目录下的代码。若跳过 `npm run build`，会出现页面样式/脚本全部 404。开发模式 `run.py` 则直接读取原始 `static/js`、`static/css`。
   - ⚠️ **首次启动需联网**：NLP 引擎首次运行会从 HuggingFace 下载模型（约数 GB），下载完成后缓存到 `model_cache_qwen/`，之后即可离线秒开。若服务器无法访问 HuggingFace，请提前准备好模型文件放到该目录。
---

## 4. 启动与运行
项目根目录下提供了多个便捷的批处理（`.bat`）启动脚本，双击即可运行。根据你的使用场景，选择对应的脚本：

**【基础本地运行】**（如果你只想在自己电脑上用）
- **`start_local.bat`** / **`start_server.bat`**：仅启动本地 Flask 后端服务器。启动后可在浏览器访问 `http://127.0.0.1:5000`。也可直接运行 `python run.py`。

**【可选操作：外网部署与后台管理】**
- **`start_tunnel.bat`**：仅启动 Cloudflare Tunnel 内网穿透服务，将本地服务暴露给公网。
- **`start_all.bat`**：**一键启动**服务器和外网穿透通道（对外发布时推荐使用）。
- **`stop_all.bat`**：一键关闭所有相关的后台服务进程。
- **`register_autostart.bat`**：开机自启注册脚本。**需右键“以管理员身份运行”**，运行后会在 Windows 计划任务中自动注册后台服务和内网穿透，实现每次开机/登录后无人值守自动运行。

> **提示**：如果您的计算机配置了英伟达显卡，运行 `check_gpu.py` 可测试 CUDA 环境是否正常工作，以确保本地 NLP 模型推理速度。
---

## 5. 常见问题 (FAQ)

**Q1: 第一次启动时为什么在“正在初始化 NLP 引擎”卡住了？**
A: 首次启动且项目里没有 `model_cache_qwen` 文件夹时，系统会连接 HuggingFace 自动下载资源文件（约几GB）。请耐心等待或开启网络代理。下载完成后会自动保存为离线文件，下次启动即可秒开。

**Q2: 前端页面修改了 JS/CSS，为什么刷新页面不生效？**
A: 页面引用的是 `dist` 目录下的混淆/压缩版代码。如果您修改了原代码，请务必执行一次 `node build.js`（或 `npm run build`）以更新 `dist` 目录下的文件。

**Q3: 提示 "Error: no test specified" 是什么意思？**
A: 这是 Node.js 在 `package.json` 中的默认占位提示，说明目前还没配置前端自动化测试脚本，您可以忽略它，这不影响系统的正常运行。
