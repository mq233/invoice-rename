#!/usr/bin/env python3
"""
批量读取 PDF 发票中的备注并重命名文件。

用法：
    python rename_invoices.py
    python rename_invoices.py /path/to/folder
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Optional

PdfReader = None


def ensure_pypdf():
    global PdfReader
    if PdfReader is not None:
        return
    try:
        from pypdf import PdfReader as _PdfReader
    except ImportError:
        print("[错误] 缺少依赖：pypdf")
        print("请先安装：pip install pypdf")
        sys.exit(1)
    PdfReader = _PdfReader


WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def ask_folder_path() -> str:
    return input("请输入包含 PDF 发票的文件夹路径：").strip().strip('"').strip("'")


def remove_whitespace(text: str) -> str:
    """去除所有空白字符（含空格、Tab、换行）。"""
    return re.sub(r"\s+", "", text)


def sanitize_filename(name: str) -> str:
    """清理不合法文件名字符并处理跨平台兼容。"""
    # 跨平台都安全：移除控制字符、常见非法字符
    sanitized = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name)
    sanitized = sanitized.strip(" .")

    if not sanitized:
        sanitized = "未命名发票"

    # Windows 保留名处理（在其他系统也保持一致，避免跨平台问题）
    if sanitized.upper() in WINDOWS_RESERVED_NAMES:
        sanitized = f"_{sanitized}"

    # 防止过长文件名
    max_len = 180
    if len(sanitized) > max_len:
        sanitized = sanitized[:max_len].rstrip(" .")

    return sanitized or "未命名发票"


def remark_from_form_fields(reader: PdfReader) -> Optional[str]:
    """优先尝试从 PDF 表单字段中读取备注。"""
    try:
        fields = reader.get_fields() or {}
    except Exception:
        return None

    remark_keys = ("备注", "備注", "remark", "note")

    # 先按字段名匹配
    for key, meta in fields.items():
        key_text = str(key).lower()
        if any(k.lower() in key_text for k in remark_keys):
            value = ""
            if isinstance(meta, dict):
                value = str(meta.get("/V") or meta.get("V") or "").strip()
            else:
                value = str(meta).strip()
            if value:
                return value

    # 再按字段值兜底（有些 PDF 的字段名不可读）
    for meta in fields.values():
        if isinstance(meta, dict):
            value = str(meta.get("/V") or meta.get("V") or "").strip()
            if value and len(value) >= 2:
                return value

    return None


def remark_from_text(reader: PdfReader) -> Optional[str]:
    """从页面文本中提取备注字段。"""
    all_text = []
    for page in reader.pages:
        try:
            page_text = page.extract_text() or ""
            if page_text:
                all_text.append(page_text)
        except Exception:
            continue

    if not all_text:
        return None

    text = "\n".join(all_text)
    lines = [ln.strip() for ln in text.splitlines()]

    def normalized(line: str) -> str:
        return remove_whitespace(line).replace("：", ":").strip()

    def collect_following(start: int, limit: int = 3) -> Optional[str]:
        collected = []
        for line in lines[start:]:
            if not line:
                continue
            nl = normalized(line)
            if not nl:
                continue
            # 如果遇到明显的新字段标签，停止收集
            if nl in {"价税合计(大写)", "开票人", "销方", "购方"}:
                break
            collected.append(line)
            if len(collected) >= limit:
                break
        if collected:
            return "".join(collected).strip()
        return None

    # 1) 同行匹配：例如 “备注: xxxx”
    for line in lines:
        if not line:
            continue
        nl = normalized(line)
        m = re.search(r"(?:备注|備注|remark|note):(.+)", nl, re.IGNORECASE)
        if m:
            candidate = m.group(1).strip()
            if candidate:
                return candidate

    # 2) 跨行匹配：上一行仅为“备注”，下一行是内容
    for i, line in enumerate(lines):
        nl = normalized(line).lower()

        # 兼容 “备注”单行写法
        if nl in {"备注", "備注", "remark", "note", "备注:", "備注:", "remark:", "note:"}:
            candidate = collect_following(i + 1, limit=3)
            if candidate:
                return candidate

        # 兼容 “备”换行“注”的拆字写法
        if nl in {"备", "備"} and i + 1 < len(lines):
            next_nl = normalized(lines[i + 1])
            if next_nl == "注":
                candidate = collect_following(i + 2, limit=3)
                if candidate:
                    return candidate

    return None


def extract_remark(pdf_path: Path) -> Optional[str]:
    """综合提取备注。"""
    ensure_pypdf()
    reader = PdfReader(str(pdf_path))

    remark = remark_from_form_fields(reader)
    if remark:
        return remark

    return remark_from_text(reader)


def resolve_unique_path(folder: Path, stem: str, suffix: str) -> Path:
    """避免重名覆盖，自动添加序号。"""
    target = folder / f"{stem}{suffix}"
    if not target.exists():
        return target

    index = 1
    while True:
        candidate = folder / f"{stem}_{index}{suffix}"
        if not candidate.exists():
            return candidate
        index += 1


def process_folder(folder: Path) -> None:
    pdf_files = [p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf"]

    if not pdf_files:
        print("[提示] 未找到 PDF 文件。")
        return

    print(f"[信息] 共找到 {len(pdf_files)} 个 PDF 文件，开始处理...\n")

    success = 0
    skipped = 0
    failed = 0

    for pdf_path in pdf_files:
        print(f"[处理] {pdf_path}")
        try:
            remark = extract_remark(pdf_path)
            if not remark:
                print("  [跳过] 未找到备注内容。")
                skipped += 1
                continue

            cleaned = sanitize_filename(remove_whitespace(remark))
            target_path = resolve_unique_path(pdf_path.parent, cleaned, pdf_path.suffix)

            if pdf_path.resolve() == target_path.resolve():
                print("  [跳过] 文件名无需修改。")
                skipped += 1
                continue

            pdf_path.rename(target_path)
            print(f"  [成功] 已重命名为：{target_path.name}")
            success += 1

        except PermissionError:
            print("  [失败] 权限不足，请检查文件是否正在被占用。")
            failed += 1
        except FileNotFoundError:
            print("  [失败] 文件不存在，可能已被移动或删除。")
            failed += 1
        except Exception as exc:
            print(f"  [失败] 处理异常：{exc}")
            failed += 1

    print("\n[完成] 处理结束")
    print(f"  成功：{success}")
    print(f"  跳过：{skipped}")
    print(f"  失败：{failed}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="读取 PDF 发票备注并批量重命名")
    parser.add_argument(
        "folder",
        nargs="?",
        help="目标文件夹路径（不填则运行时输入）",
    )
    return parser.parse_args()


def wait_for_any_key() -> None:
    """在 Windows 控制台中等待按键，避免窗口闪退。"""
    if os.name != "nt":
        return
    print("\n按任意键退出...")
    try:
        import msvcrt

        msvcrt.getch()
    except Exception:
        # 兜底：某些环境不支持 msvcrt.getch 时退化为回车确认
        input()


def main() -> None:
    args = parse_args()
    folder_input = args.folder or ask_folder_path()

    if not folder_input:
        print("[错误] 路径不能为空。")
        sys.exit(1)

    folder = Path(folder_input).expanduser()

    if not folder.exists():
        print(f"[错误] 路径不存在：{folder}")
        sys.exit(1)
    if not folder.is_dir():
        print(f"[错误] 该路径不是文件夹：{folder}")
        sys.exit(1)

    process_folder(folder)


if __name__ == "__main__":
    exit_code = 0
    try:
        main()
    except SystemExit as exc:
        if isinstance(exc.code, int):
            exit_code = exc.code
        elif exc.code is None:
            exit_code = 0
        else:
            exit_code = 1
    except Exception as exc:
        print(f"[失败] 未处理异常：{exc}")
        exit_code = 1
    finally:
        wait_for_any_key()
    raise SystemExit(exit_code)
