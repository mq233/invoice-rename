# 发票备注重命名工具

## 1. 项目说明

本项目用于批量处理 PDF 发票文件：

- 输入一个本地文件夹路径（兼容 Windows、macOS、Linux）。
- 递归遍历该目录下所有 PDF 文件。
- 自动读取每个 PDF 的“备注”内容。
- 将 PDF 文件重命名为备注内容，并去除备注中的空格、换行等空白字符。
- 自动处理文件名非法字符、重名冲突（自动追加 `_1`、`_2`...）。

### 当前实现特点

- 优先从 PDF 表单字段读取备注。
- 若无表单字段，回退到页面文本解析。
- 已兼容“备注”被拆成两行（`备` + `注`）的电子发票格式。
- 在 Windows 下执行结束后会提示“按任意键退出...”，避免窗口闪退。

## 2. 项目文件结构

```text
invoice-rename/
├─ rename_invoices.py           # 主脚本
├─ dist/
│  ├─ invoice_renamer.exe       # Windows 可执行文件（标准文件名）
├─ build/                       # PyInstaller 构建中间目录
├─ invoice_renamer.spec         # PyInstaller 配置
└─ README.md                    # 项目说明文档
```

## 3. 源码运行方法

### 3.1 安装依赖

```bash
pip install pypdf
```

### 3.2 运行脚本

```bash
python rename_invoices.py
```

或直接传入目标目录：

```bash
python rename_invoices.py "E:\专线材料\每月专线发票\测试"
```

## 4. Windows 打包方法（无需目标机器安装 Python）

### 4.1 安装打包工具

```bash
pip install pyinstaller pypdf
```

### 4.2 生成单文件 EXE

在项目根目录执行：

```bash
python -m PyInstaller --onefile --name invoice_renamer rename_invoices.py
```

生成结果：

- `dist\invoice_renamer.exe`

### 4.3 常见打包报错

如果提示 `PermissionError: [WinError 5]` 且目标是 `dist\invoice_renamer.exe`，通常是该 EXE 正在运行被占用。

处理方式：

1. 关闭所有该程序窗口。
2. 在 PowerShell 执行：

```powershell
Get-Process | Where-Object { $_.ProcessName -eq 'invoice_renamer' } | Stop-Process -Force
```

3. 重新执行打包命令。

## 5. EXE 使用方法

### 5.1 双击运行

双击 `dist\invoice_renamer.exe`，根据提示输入文件夹路径。

### 5.2 命令行运行

```powershell
.\dist\invoice_renamer.exe "E:\专线材料\每月专线发票\测试"
```

### 5.3 运行结果说明

程序会逐个文件输出：

- `[成功]` 已重命名
- `[跳过]` 未找到备注或无需改名
- `[失败]` 权限不足、文件不存在或其他异常

结束后会输出汇总：成功数、跳过数、失败数。

## 6. 备注提取规则说明

当前脚本会按以下顺序提取备注：

1. PDF 表单字段（字段名包含 `备注/備注/remark/note`）。
2. 文本中同行格式（如 `备注: xxxx`）。
3. 文本中跨行格式（如先出现 `备注`，下一行是内容）。
4. 文本中拆字格式（如 `备`、`注` 分两行，后续行为备注内容）。

## 7. 注意事项

- 建议先在测试目录验证，再用于正式票据目录。
- 对扫描版（纯图片）PDF，若无可提取文本，可能无法获取备注，会被跳过。
- 重命名会直接修改原文件名，必要时请提前备份。
