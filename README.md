# ICO 生成器 v2.1.2

一个简单易用的跨平台图标生成工具，支持 **ICO (Windows)** 与 **ICNS (macOS)** 双格式输出、多种预设尺寸与自定义尺寸、三种缩放模式以及批量生成与 ZIP 打包。

🔗 **在线演示**：<https://mufeesama.github.io/ico-generator/> —— 无需安装，直接在浏览器内生成图标。

🇨🇳 **国内镜像（魔搭创空间）**：<https://mufeesama-ico-generator.ms.show/>

![ICO Generator](screenshot.png)

## 功能特性

- 🖼️ **批量处理** - 支持添加多张图片或导入整个文件夹，自动处理同名文件防覆盖
- 📁 **拖放上传** - 支持直接拖放图片到指定区域，桌面端与浏览器端双模兼容
- 📐 **多种尺寸** - 12 种预设尺寸（16×16 到 1024×1024），支持自定义尺寸（1~1024px）
- 🍎 **双格式输出** - 支持 Windows `.ico` 与 macOS `.icns` 格式，根据操作系统自动匹配默认格式
- 🎨 **颜色与缩放模式** - 支持 RGB/Alpha (32位带透明) 和 RGB (24位白底无透明)，提供填充、适应、拉伸三种缩放模式
- 📦 **打包 ZIP** - 支持一键将生成的图标打包为 UTF-8 兼容的 ZIP 压缩包
- 🌙 **深色模式** - 内置浅色/深色主题切换并自动记忆偏好

## 技术栈

- **Python** - 后端逻辑 + ICO/ICNS 二进制生成
- **pywebview** - 轻量级桌面应用容器
- **PIL/Pillow** - LANCZOS 高质量图像重采样与通道处理
- **HTML/CSS/JS** - 响应式前端界面（支持脱离后端直接在浏览器独立运行）

## 安装与运行

### 方法一：运行源码

1. 安装依赖
```bash
pip install -r requirements.txt
```

2. 启动桌面端应用
```bash
python main.py
```

3. 运行自动化测试
```bash
python -m unittest discover -s tests -v
```

### 方法二：打包可执行文件

```bash
pip install pyinstaller
python -m PyInstaller --clean icon_generator.spec
```

- Windows 打包产物位于 `dist/ICO.exe`
- macOS 打包产物位于 `dist/ICO.app`

### 方法三：浏览器直接使用（无需安装）

访问 [在线演示](https://mufeesama.github.io/ico-generator/)。前端会自动降级为纯浏览器模式，改用 HTML5 文件选择、Canvas 高质量缩放与客户端 ICO/ICNS 二进制构建，不依赖任何后端。

## 项目结构

```
ico-generator/
├── main.py                 # Python 主程序与 pywebview API
├── index.html              # 应用主页面（同时是 GitHub Pages 演示入口）
├── style.css               # 样式表
├── app.js                  # 前端交互与浏览器端二进制构建逻辑
├── requirements.txt        # Python 依赖
├── icon_generator.spec     # PyInstaller 打包配置
├── build.ps1               # PowerShell 打包脚本
├── screenshot.png          # 界面截图
├── README.md               # 项目说明文档
├── AGENTS.md               # 开发者与架构指南
└── tests/                  # 自动化单元测试
    └── test_ico_generator.py
```

> **关于前端文件的位置**：`index.html` / `style.css` / `app.js` 放在仓库根目录，是为了同时服务两个用途——桌面端由 `pywebview` 加载，在线演示由 GitHub Pages 根部署直接托管。两者共用同一份文件，**不存在副本**，请勿将其视为冗余文件删除或复制出一份 `web/` 目录。

## 许可证
Apache License 2.0
