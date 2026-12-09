# AGEssay-Paper

英文期刊论文语言润色与同行审稿工具，版本 1.2.1。支持 DOCX、TXT 和带文本层的 PDF，可按章节检查语法、表达、研究主张与证据，定位审阅意见引用的原文，并生成 PDF 报告。

## 运行

在 Windows 上安装 Python 3.12 或 3.13，在仓库根目录运行以下命令。

    python -m pip install -r source/requirements.txt
    python source/app.py

默认使用本地规则。深度润色和同行审稿使用自己配置的兼容 API，提交论文前由用户确认。参考库保留出处和写作观察，完整论文和教材可从原始来源取得。Windows 打包配置在 build/AGEssay.spec。

应用源码沿用 AGPL-3.0-or-later。第三方组件和字体许可见 THIRD_PARTY.md。
