# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "mcp>=1.0,<2",
#     "pandas>=2.0.0",
#     "numpy>=1.24.0",
#     "openpyxl>=3.1.0",
#     "xlrd>=2.0.1",
#     "python-docx>=1.1.0",
#     "matplotlib>=3.7.0",
#     "requests>=2.31.0",
# ]
# ///
"""
Python MCP Server - Local Mode
使用 exec 執行，避免 subprocess 權限問題
加強 stdio 保護，防止 MCP 斷線
支援 Python 2.x 語法自動 fallback
"""

from mcp.server.fastmcp import FastMCP
# from fastmcp.utilities.types import Image  # 註解：與 Pydantic schema generation 衝突
# from mcp.types import ImageContent  # 註解：未使用
import os
import sys
import tempfile
from datetime import datetime
from typing import Dict, Any, Literal, List
from pathlib import Path
import traceback
from io import StringIO
import contextlib
import threading
import builtins

# 預先載入重型模組，避免在 asyncio thread executor 中首次 import 導致 import lock 死鎖
# FastMCP 的同步 tool 函數在 thread executor 中執行，若在其中首次觸發大型模組 import，
# 會因 Python import lock 與 asyncio event loop 交互而產生死鎖
import pandas as pd
import openpyxl
import numpy
from docx import Document as _Document  # python-docx

# 初始化 FastMCP server
mcp = FastMCP(
    "Python Tools Server",
    instructions="""Use this server's tools for any Python-related operation:
- Run code/files: python_execute (mode=code for snippets, mode=file for .py files)
- Evaluate expressions: python_eval
- Analyze structure: python_analyze
- Excel processing: read_excel, analyze_excel, list_excel_sheets, extract_excel_data
- Word processing: read_word_document, extract_word_text, analyze_word_document

Prefer this over local Bash python/py invocations.

Known limitations and best practices:
- read_excel: For large files, the tool returns oversized=true with a
  suggested fallback (use python_execute with openpyxl read_only=True).
  Do NOT attempt to read the tool-results file chunk-by-chunk in a subagent;
  it will exhaust context. Follow the suggested_action instead.
- File paths: pass Windows absolute paths directly (e.g. C:\\Users\\...).
  The server runs on the host filesystem; do NOT use Docker container paths
  like /app/projects/...
- Python 2.7 fallback: python_execute auto-detects Python 2.x syntax errors
  and falls back to local Python 2.x interpreter if available."""
)

# ========== 關鍵修正：強化輸出捕獲工具 ==========

@contextlib.contextmanager
def capture_output():
    """更嚴格的輸出捕獲，保護 MCP 通訊"""
    # 保存原始的 Python 層面的 stdout/stderr
    old_stdout = sys.stdout
    old_stderr = sys.stderr
    
    # 保存原始的文件描述符
    stdout_fd = sys.stdout.fileno()
    stderr_fd = sys.stderr.fileno()
    old_stdout_fd = os.dup(stdout_fd)
    old_stderr_fd = os.dup(stderr_fd)
    
    try:
        # 創建臨時文件來捕獲底層輸出
        stdout_temp = tempfile.TemporaryFile(mode='w+t', encoding='utf-8')
        stderr_temp = tempfile.TemporaryFile(mode='w+t', encoding='utf-8')
        
        # Python 層面的重定向
        stdout_buffer = StringIO()
        stderr_buffer = StringIO()
        sys.stdout = stdout_buffer
        sys.stderr = stderr_buffer
        
        # 文件描述符層面的重定向
        os.dup2(stdout_temp.fileno(), stdout_fd)
        os.dup2(stderr_temp.fileno(), stderr_fd)
        
        yield stdout_buffer, stderr_buffer, stdout_temp, stderr_temp
        
    finally:
        # 刷新緩衝區（安全檢查）
        try:
            if hasattr(sys.stdout, 'flush') and not getattr(sys.stdout, 'closed', False):
                sys.stdout.flush()
            if hasattr(sys.stderr, 'flush') and not getattr(sys.stderr, 'closed', False):
                sys.stderr.flush()
        except (ValueError, OSError):
            pass  # 忽略已關閉的流
        
        # 恢復文件描述符（關鍵！必須先恢復這個）
        try:
            os.dup2(old_stdout_fd, stdout_fd)
            os.dup2(old_stderr_fd, stderr_fd)
            os.close(old_stdout_fd)
            os.close(old_stderr_fd)
        except (OSError, ValueError):
            pass  # 防止重複關閉
        
        # 恢復 Python 層面的 stdout/stderr
        sys.stdout = old_stdout
        sys.stderr = old_stderr
        
        # 關閉臨時文件
        try:
            stdout_temp.close()
            stderr_temp.close()
        except:
            pass

# ========== 建立受限執行環境 ==========

def create_restricted_namespace(filepath: str = None):
    """創建受限的執行命名空間"""
    import builtins
    
    # 創建自定義的 open 函數，防止寫入特定文件
    original_open = builtins.open
    
    def restricted_open(file, mode='r', *args, **kwargs):
        # 防止打開 /dev/null 等特殊文件
        if isinstance(file, str):
            if '/dev/null' in file or 'nul' in file.lower():
                raise PermissionError(f"不允許訪問特殊文件: {file}")
        return original_open(file, mode, *args, **kwargs)
    
    # 保護 sys 模組
    class ProtectedSys:
        def __init__(self):
            self.argv = sys.argv.copy()
            self.path = sys.path.copy()
            self.modules = sys.modules
            self.version = sys.version
            self.version_info = sys.version_info
            self.platform = sys.platform
            self.executable = sys.executable
            
            # 創建安全的 stdout/stderr
            self._stdout = StringIO()
            self._stderr = StringIO()
            
        @property
        def stdout(self):
            return self._stdout
        
        @property
        def stderr(self):
            return self._stderr
        
        def exit(self, code=0):
            raise SystemExit(code)
    
    # 保護 os 模組
    class ProtectedOs:
        def __init__(self):
            self.name = os.name
            self.getcwd = os.getcwd
            self.listdir = os.listdir
            self.path = os.path
            self.environ = dict(os.environ)  # 複製環境變量
            
        def close(self, fd):
            # 防止關閉 stdio
            if fd in [0, 1, 2]:
                raise PermissionError(f"不允許關閉標準流: fd={fd}")
            return os.close(fd)
        
        def dup2(self, fd1, fd2):
            # 防止重定向 stdio
            if fd2 in [0, 1, 2]:
                raise PermissionError(f"不允許重定向標準流: fd={fd2}")
            return os.dup2(fd1, fd2)
    
    # 創建受限的 builtins
    restricted_builtins = {
        k: v for k, v in builtins.__dict__.items()
        if k not in ['exec', 'eval', 'compile']  # 移除這些以防止嵌套執行
    }
    restricted_builtins['open'] = restricted_open
    
    namespace = {
        '__name__': '__main__',
        '__file__': filepath if filepath else '<inline>',
        '__doc__': None,
        '__package__': None,
        '__loader__': None,
        '__spec__': None,
        '__builtins__': restricted_builtins,
        'sys': ProtectedSys(),
        'os': ProtectedOs(),
    }
    
    return namespace

# ========== 核心執行工具（使用 exec） ==========

@mcp.tool()
def python_execute(
    input: str,
    mode: Literal["auto", "file", "code"] = "auto",
    max_output: int = 500,
    args: str = ""
) -> Dict[str, Any]:
    """
    執行 Python 程式碼或檔案
    
    Args:
        input: Python 檔案路徑或程式碼內容
        mode: 執行模式 - auto(自動偵測)、file(檔案)、code(程式碼)
        max_output: 最大輸出行數（預設500行）
        args: 執行參數（會設定到 sys.argv）
    
    Returns:
        執行結果，包含輸出、錯誤、執行時間等
    """
    start_time = datetime.now()
    
    # 智慧模式偵測
    if mode == "auto":
        # 檢查是否為檔案路徑
        if (len(input) < 260 and  # Windows 路徑長度限制
            '\n' not in input and 
            (input.endswith('.py') or Path(input).exists())):
            mode = "file"
        else:
            mode = "code"
    
    try:
        # 根據模式處理
        if mode == "file":
            # 檔案模式
            if not Path(input).exists():
                return {
                    "success": False,
                    "error": f"檔案不存在: {input}",
                    "current_dir": os.getcwd()
                }
            
            # 讀取檔案內容
            with open(input, 'r', encoding='utf-8') as f:
                code = f.read()
            
            filepath = input
        else:
            # 程式碼模式
            code = input
            filepath = None
        
        # 執行程式碼
        result = _execute_code_safe(code, max_output, args, filepath)
        
        # 計算執行時間
        execution_time = (datetime.now() - start_time).total_seconds()
        result['execution_time'] = f"{execution_time:.2f}秒"
        result['mode'] = mode
        result['python_version'] = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        if filepath:
            result['file'] = filepath
        
        return result
        
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "traceback": traceback.format_exc(),
            "execution_time": f"{(datetime.now() - start_time).total_seconds():.2f}秒",
            "mode": mode
        }

def _check_dangerous_code(code: str) -> tuple[bool, str]:
    """檢查程式碼是否包含危險操作"""
    dangerous_patterns = [
        ('sys.stdout.close', '關閉標準輸出'),
        ('sys.stderr.close', '關閉標準錯誤'),
        ('sys.stdout = open(os.devnull', '重定向到 /dev/null'),
        ('sys.stderr = open(os.devnull', '重定向到 /dev/null'),
        ('os.close(0)', '關閉標準輸入'),
        ('os.close(1)', '關閉標準輸出'),
        ('os.close(2)', '關閉標準錯誤'),
        ('os.dup2', '文件描述符重定向'),
        ('/dev/null', '訪問 /dev/null'),
        ('os.devnull', '訪問 os.devnull'),
    ]
    
    for pattern, description in dangerous_patterns:
        if pattern in code:
            return False, f"程式碼包含可能影響 MCP 通訊的操作: {description} ({pattern})"
    
    return True, ""

# ========== Python 2.x 自動 Fallback ==========

def _detect_python2_syntax(code: str) -> bool:
    """偵測 Python 2.x 特有語法"""
    import re
    python2_patterns = [
        r'^\s*print\s+[^(=]',           # print "hello" (無括號)
        r'^\s*except\s+\w+\s*,\s*\w+',  # except Exception, e:
        r'^\s*raise\s+\w+\s*,',         # raise Exception, "msg"
        r'<>\s*',                        # <> 不等於運算子
    ]
    for pattern in python2_patterns:
        if re.search(pattern, code, re.MULTILINE):
            return True
    return False

def _find_python2() -> str | None:
    """搜尋本地 Python 2.x 直譯器"""
    import shutil
    import subprocess as _sp
    candidates = ["python2", "python2.8", "python2.7", "python"]
    for cmd in candidates:
        path = shutil.which(cmd)
        if path:
            try:
                result = _sp.run(
                    [path, "--version"], capture_output=True, text=True, timeout=5
                )
                version_str = result.stdout + result.stderr
                if "Python 2" in version_str:
                    return path
            except Exception:
                continue
    return None

def _execute_with_python2(code: str, filepath: str = None, max_output: int = 500) -> Dict[str, Any]:
    """使用本地 Python 2.x 透過 subprocess 執行"""
    import subprocess as _sp
    python2_cmd = _find_python2()
    if not python2_cmd:
        return {
            "success": False,
            "error": "偵測到 Python 2.x 語法，但找不到本地 Python 2.x 直譯器",
            "suggestion": "請確認 Python 2.x 已安裝且在 PATH 中"
        }
    try:
        if filepath:
            proc = _sp.run(
                [python2_cmd, filepath],
                capture_output=True, text=True, timeout=30
            )
        else:
            proc = _sp.run(
                [python2_cmd, "-c", code],
                capture_output=True, text=True, timeout=30
            )
        stdout_lines = proc.stdout.split('\n') if proc.stdout else []
        stdout_text = proc.stdout
        if len(stdout_lines) > max_output:
            stdout_text = '\n'.join(stdout_lines[:max_output]) + f"\n\n[輸出已截斷: 前 {max_output} 行，共 {len(stdout_lines)} 行]"
        return {
            "success": proc.returncode == 0,
            "stdout": stdout_text,
            "stderr": proc.stderr[:1000] if proc.stderr else "",
            "python_version": f"2.x ({python2_cmd})",
            "note": "偵測到 Python 2.x 語法，已自動使用本地 Python 2.x 執行"
        }
    except _sp.TimeoutExpired:
        return {"success": False, "error": "Python 2.x 執行逾時（30秒）"}
    except Exception as e:
        return {"success": False, "error": f"Python 2.x 執行失敗: {str(e)}"}

def _execute_code_safe(code: str, max_output: int, args: str, filepath: str = None) -> Dict[str, Any]:
    """安全執行 Python 程式碼（使用 exec）- 加強保護"""
    
    # 檢查危險操作
    is_safe, warning = _check_dangerous_code(code)
    if not is_safe:
        return {
            'success': False,
            'error': warning,
            'suggestion': '請移除會影響標準輸入輸出的操作，或考慮使用其他方式達到相同目的'
        }
    
    # 保存原始 sys.argv
    original_argv = sys.argv.copy()
    
    # 創建執行緒局部存儲，防止並發問題
    result_container = {}
    exception_container = {}
    
    def execute_in_thread():
        """在獨立執行緒中執行程式碼"""
        try:
            # 設定 sys.argv
            if filepath:
                sys.argv = [filepath]
            else:
                sys.argv = ['<inline>']
            
            if args:
                sys.argv.extend(args.split())
            
            # 捕獲輸出（使用強化版本）
            with capture_output() as (stdout_buffer, stderr_buffer, stdout_temp, stderr_temp):
                # 建立受限執行環境
                namespace = create_restricted_namespace(filepath)
                
                # 重新導入必要的標準模組到 namespace
                namespace['sys'] = sys  # 使用真實的 sys
                namespace['os'] = os    # 使用真實的 os
                
                # 執行程式碼
                if filepath:
                    exec(compile(code, filepath, 'exec'), namespace)
                else:
                    exec(code, namespace)
                
                # 取得輸出
                stdout_text = stdout_buffer.getvalue()
                stderr_text = stderr_buffer.getvalue()
                
                # 如果 StringIO 沒有內容，嘗試從臨時文件讀取
                if not stdout_text:
                    stdout_temp.seek(0)
                    stdout_text = stdout_temp.read()
                if not stderr_text:
                    stderr_temp.seek(0)
                    stderr_text = stderr_temp.read()
            
            # 處理輸出限制
            stdout_lines = stdout_text.split('\n') if stdout_text else []
            if len(stdout_lines) > max_output:
                truncated = '\n'.join(stdout_lines[:max_output])
                stdout_text = f"{truncated}\n\n[輸出已截斷: 顯示前 {max_output} 行，共 {len(stdout_lines)} 行]"
            
            result_container['result'] = {
                "success": True,
                "stdout": stdout_text,
                "stderr": stderr_text[:1000] if stderr_text else "",
                "lines_output": len(stdout_lines)
            }
            
        except SyntaxError as e:
            # 檢查是否為 Python 2.x 語法
            if _detect_python2_syntax(code):
                result_container['result'] = _execute_with_python2(code, filepath, max_output)
                return
            exception_container['error'] = {
                "success": False,
                "error": f"語法錯誤: {e.msg}",
                "line": e.lineno if hasattr(e, 'lineno') else None,
                "offset": e.offset if hasattr(e, 'offset') else None
            }
        except SystemExit as e:
            # 正常的 sys.exit() 調用
            result_container['result'] = {
                "success": True,
                "stdout": stdout_buffer.getvalue() if 'stdout_buffer' in locals() else "",
                "stderr": stderr_buffer.getvalue() if 'stderr_buffer' in locals() else "",
                "exit_code": e.code if hasattr(e, 'code') else 0,
                "lines_output": 0
            }
        except Exception as e:
            exception_container['error'] = {
                "success": False,
                "error": str(e),
                "error_type": type(e).__name__,
                "traceback": traceback.format_exc()
            }
        finally:
            # 恢復原始 sys.argv
            sys.argv = original_argv
    
    # 在當前執行緒執行（不使用獨立執行緒，避免複雜性）
    execute_in_thread()

    # 強制垃圾回收，釋放 exec 中殘留的檔案 handle（如 openpyxl Workbook、pd.ExcelFile）
    import gc
    gc.collect()

    # 返回結果
    if 'result' in result_container:
        return result_container['result']
    elif 'error' in exception_container:
        return exception_container['error']
    else:
        return {
            "success": False,
            "error": "未知執行錯誤",
            "traceback": "無法取得詳細錯誤資訊"
        }

# ========== 快速執行工具（針對簡單任務） ==========

@mcp.tool()
def python_eval(expression: str) -> str:
    """
    快速評估 Python 表達式（適合簡單計算）
    
    Args:
        expression: Python 表達式
    
    Returns:
        計算結果（純文字格式以節省 token）
    """
    try:
        # 安全的評估環境
        safe_dict = {
            'abs': abs, 'round': round, 'min': min, 'max': max,
            'sum': sum, 'len': len, 'pow': pow,
            'int': int, 'float': float, 'str': str,
            'list': list, 'dict': dict, 'tuple': tuple,
            'range': range, 'enumerate': enumerate,
            'sorted': sorted, 'reversed': reversed,
            'zip': zip, 'map': map, 'filter': filter,
        }
        
        result = eval(expression, {"__builtins__": {}}, safe_dict)
        return f"{expression} = {result}"
    except Exception as e:
        return f"錯誤: {str(e)}"

# ========== 檔案分析工具 ==========

@mcp.tool()
def python_analyze(filepath: str, include_ast: bool = False) -> str:
    """
    分析 Python 檔案結構
    
    Args:
        filepath: Python 檔案路徑
        include_ast: 是否包含 AST 分析（會增加 token 消耗）
    
    Returns:
        精簡的分析結果
    """
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        
        lines = content.split('\n')
        
        # 基本統計
        stats = {
            'lines': len(lines),
            'chars': len(content),
            'functions': [],
            'classes': [],
            'imports': []
        }
        
        # 快速掃描
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped.startswith('def '):
                func_name = stripped[4:].split('(')[0].strip()
                stats['functions'].append(f"L{i}: {func_name}")
            elif stripped.startswith('class '):
                class_name = stripped[6:].split('(')[0].split(':')[0].strip()
                stats['classes'].append(f"L{i}: {class_name}")
            elif stripped.startswith('import ') or stripped.startswith('from '):
                stats['imports'].append(stripped[:50])  # 限制長度
        
        # 格式化輸出
        result = f"""檔案: {os.path.basename(filepath)}
大小: {stats['lines']} 行, {stats['chars']} 字元
函數({len(stats['functions'])}): {', '.join(f.split(': ')[1] for f in stats['functions'][:10])}
類別({len(stats['classes'])}): {', '.join(c.split(': ')[1] for c in stats['classes'][:10])}
導入({len(stats['imports'])}): {', '.join(stats['imports'][:5])}"""
        
        if include_ast:
            import ast
            try:
                tree = ast.parse(content)
                result += f"\nAST 節點數: {len(list(ast.walk(tree)))}"
            except:
                result += "\nAST 解析失敗"
        
        return result
        
    except Exception as e:
        return f"分析失敗: {str(e)}"

# ========== 語法檢查工具 ==========

@mcp.tool()
def python_check_syntax(code: str) -> str:
    """
    檢查 Python 程式碼語法
    
    Args:
        code: Python 程式碼或檔案路徑
    
    Returns:
        檢查結果
    """
    try:
        # 判斷是檔案還是程式碼
        if len(code) < 260 and '\n' not in code and code.endswith('.py'):
            # 可能是檔案路徑
            if Path(code).exists():
                with open(code, 'r', encoding='utf-8') as f:
                    actual_code = f.read()
                    filename = code
            else:
                actual_code = code
                filename = '<string>'
        else:
            actual_code = code
            filename = '<string>'
        
        # 語法檢查
        compile(actual_code, filename, 'exec')
        
        # 基本程式碼品質檢查
        issues = []
        lines = actual_code.split('\n')
        
        for i, line in enumerate(lines, 1):
            if len(line) > 100:
                issues.append(f"L{i}: 行太長({len(line)}字)")
            if '\t' in line:
                issues.append(f"L{i}: 包含 Tab")
        
        if issues:
            return f"✓ 語法正確\n注意: {'; '.join(issues[:5])}"
        else:
            return "✓ 語法正確，無明顯問題"
            
    except SyntaxError as e:
        return f"✗ 語法錯誤 L{e.lineno}: {e.msg}"
    except Exception as e:
        return f"✗ 檢查失敗: {str(e)}"

# ========== Python 環境資訊工具 ==========

@mcp.tool()
def python_info() -> str:
    """
    取得 Python 環境資訊
    
    Returns:
        環境資訊
    """
    import platform
    
    info = []
    info.append(f"Python 版本: {sys.version}")
    info.append(f"Python 版本號: {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")
    info.append(f"平台: {platform.platform()}")
    info.append(f"系統: {platform.system()} {platform.release()}")
    info.append(f"機器類型: {platform.machine()}")
    info.append(f"處理器: {platform.processor()}")
    info.append(f"Python 執行檔: {sys.executable}")
    info.append(f"工作目錄: {os.getcwd()}")
    info.append(f"編碼: {sys.getdefaultencoding()}")
    info.append(f"檔案系統編碼: {sys.getfilesystemencoding()}")
    
    # 檢查重要模組
    important_modules = ['numpy', 'pandas', 'requests', 'pip', 'fastmcp']
    installed = []
    for module in important_modules:
        try:
            __import__(module)
            installed.append(module)
        except ImportError:
            pass
    
    if installed:
        info.append(f"已安裝模組: {', '.join(installed)}")
    
    # Python 路徑（只顯示前3個）
    if sys.path:
        info.append(f"Python 路徑 (前3個):")
        for p in sys.path[:3]:
            info.append(f"  - {p}")
    
    return "\n".join(info)

# ========== 列出檔案工具 ==========

@mcp.tool()
def list_python_files(
    directory: str = ".",
    max_files: int = 20,
    pattern: str = "*.py"
) -> str:
    """
    列出 Python 檔案
    
    Args:
        directory: 目錄路徑
        max_files: 最大檔案數
        pattern: 檔案模式
    
    Returns:
        檔案列表
    """
    try:
        from pathlib import Path
        
        path = Path(directory)
        if not path.exists():
            return f"目錄不存在: {directory}"
        
        files = list(path.glob(pattern))[:max_files]
        
        if not files:
            return f"未找到符合 {pattern} 的檔案"
        
        # 精簡輸出格式
        file_list = []
        for f in files:
            size = f.stat().st_size
            size_str = f"{size}B" if size < 1024 else f"{size/1024:.1f}KB"
            file_list.append(f"{f.name} ({size_str})")
        
        return f"找到 {len(files)} 個檔案:\n" + '\n'.join(file_list)
        
    except Exception as e:
        return f"列出失敗: {str(e)}"

# ========== Word 文件處理工具 ==========

@mcp.tool()
def read_word_document(
    filepath: str,
    include_tables: bool = True,
    max_paragraphs: int = 100
) -> Dict[str, Any]:
    """
    讀取 Word 文件內容

    Args:
        filepath: Word 檔案路徑 (.docx)
        include_tables: 是否包含表格內容
        max_paragraphs: 最大段落數（防止輸出過長）

    Returns:
        文件內容，包含段落和表格
    """
    try:
        from docx import Document

        if not Path(filepath).exists():
            return {
                "success": False,
                "error": f"檔案不存在: {filepath}"
            }

        doc = Document(filepath)

        # 提取段落
        paragraphs = []
        for i, para in enumerate(doc.paragraphs[:max_paragraphs], 1):
            if para.text.strip():
                paragraphs.append({
                    "index": i,
                    "text": para.text
                })

        result = {
            "success": True,
            "filepath": filepath,
            "total_paragraphs": len(doc.paragraphs),
            "paragraphs": paragraphs,
            "truncated": len(doc.paragraphs) > max_paragraphs
        }

        # 提取表格
        if include_tables and doc.tables:
            tables_data = []
            for i, table in enumerate(doc.tables, 1):
                rows_data = []
                for row in table.rows:
                    cells = [cell.text for cell in row.cells]
                    rows_data.append(cells)
                tables_data.append({
                    "index": i,
                    "rows": rows_data
                })
            result["tables"] = tables_data
            result["total_tables"] = len(doc.tables)

        return result

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "error_type": type(e).__name__,
            "traceback": traceback.format_exc()
        }

@mcp.tool()
def extract_word_text(filepath: str, max_length: int = 5000) -> str:
    """
    提取 Word 文件的純文字內容（精簡版，節省 token）

    Args:
        filepath: Word 檔案路徑 (.docx)
        max_length: 最大文字長度（防止輸出過長）

    Returns:
        純文字內容或錯誤訊息
    """
    try:
        from docx import Document

        if not Path(filepath).exists():
            return f"錯誤: 檔案不存在 - {filepath}"

        doc = Document(filepath)

        # 提取所有段落文字
        text_content = []
        for para in doc.paragraphs:
            if para.text.strip():
                text_content.append(para.text)

        # 提取表格文字
        for table in doc.tables:
            for row in table.rows:
                row_text = ' | '.join(cell.text for cell in row.cells)
                if row_text.strip():
                    text_content.append(row_text)

        full_text = '\n'.join(text_content)

        # 限制長度
        if len(full_text) > max_length:
            full_text = full_text[:max_length] + f"\n\n[文字已截斷，原長度: {len(full_text)} 字元]"

        # 組合結果
        result = f"""檔案: {os.path.basename(filepath)}
段落數: {len(doc.paragraphs)}
表格數: {len(doc.tables)}
{'='*50}
{full_text}"""

        return result

    except Exception as e:
        return f"錯誤: {type(e).__name__} - {str(e)}"

@mcp.tool()
def analyze_word_document(filepath: str) -> str:
    """
    分析 Word 文件結構

    Args:
        filepath: Word 檔案路徑 (.docx)

    Returns:
        文件結構分析
    """
    try:
        from docx import Document

        if not Path(filepath).exists():
            return f"檔案不存在: {filepath}"

        doc = Document(filepath)

        # 統計資訊
        stats = {
            'paragraphs': len(doc.paragraphs),
            'tables': len(doc.tables),
            'sections': len(doc.sections),
            'styles': set()
        }

        # 收集段落樣式
        for para in doc.paragraphs:
            if para.style:
                stats['styles'].add(para.style.name)

        # 表格統計
        table_info = []
        for i, table in enumerate(doc.tables, 1):
            table_info.append(f"表格{i}: {len(table.rows)}行 x {len(table.columns)}列")

        result = f"""檔案: {os.path.basename(filepath)}
段落數: {stats['paragraphs']}
表格數: {stats['tables']}
節數: {stats['sections']}
樣式數: {len(stats['styles'])}
常用樣式: {', '.join(list(stats['styles'])[:5])}
{'='*50}
表格資訊:
{chr(10).join(table_info[:10]) if table_info else '無表格'}"""

        return result

    except Exception as e:
        return f"分析失敗: {type(e).__name__} - {str(e)}"

# 註解：此函數因 Pydantic schema generation 問題已停用
# 替代方案：使用 get_word_images_info() 獲取 base64 編碼的圖片
# @mcp.tool()
# def extract_word_images(filepath: str) -> List[Image]:
#     """
#     從 Word 文件中提取所有圖片
#
#     Args:
#         filepath: Word 檔案路徑 (.docx)
#
#     Returns:
#         圖片列表（FastMCP Image 物件）
#
#     注意：此函數直接返回圖片資料，不會寫入檔案系統
#     """
#     try:
#         import zipfile
#
#         if not Path(filepath).exists():
#             # 返回錯誤訊息時，不能返回 Image 類型，所以這裡會拋出例外
#             raise FileNotFoundError(f"檔案不存在: {filepath}")
#
#         images = []
#
#         # 使用 zipfile 打開 .docx 文件
#         with zipfile.ZipFile(filepath, 'r') as zip_ref:
#             # 找出所有圖片檔案
#             image_files = [f for f in zip_ref.namelist() if f.startswith('word/media/')]
#
#             if not image_files:
#                 # 沒有圖片時返回空列表
#                 return []
#
#             # 提取每個圖片
#             for img_file in image_files:
#                 # 讀取圖片資料
#                 image_data = zip_ref.read(img_file)
#
#                 # 判斷圖片格式
#                 filename = Path(img_file).name
#                 file_ext = Path(filename).suffix.lower().lstrip('.')
#
#                 # 映射副檔名到 MIME type
#                 mime_type_map = {
#                     'png': 'image/png',
#                     'jpg': 'image/jpeg',
#                     'jpeg': 'image/jpeg',
#                     'gif': 'image/gif',
#                     'bmp': 'image/bmp',
#                     'webp': 'image/webp',
#                     'emf': 'image/emf',
#                     'wmf': 'image/wmf'
#                 }
#
#                 mime_type = mime_type_map.get(file_ext, 'image/png')
#
#                 # 建立 FastMCP Image 物件
#                 img = Image(data=image_data, mime_type=mime_type)
#                 images.append(img)
#
#         return images
#
#     except Exception as e:
#         # 錯誤處理：由於返回類型是 List[Image]，這裡拋出例外讓 FastMCP 處理
#         raise RuntimeError(f"提取圖片失敗: {type(e).__name__} - {str(e)}")

@mcp.tool()
def list_word_images(filepath: str) -> str:
    """
    列出 Word 文件中的所有圖片資訊（不提取圖片）

    Args:
        filepath: Word 檔案路徑 (.docx)

    Returns:
        圖片列表資訊（精簡格式）
    """
    try:
        import zipfile

        if not Path(filepath).exists():
            return f"檔案不存在: {filepath}"

        images_info = []
        total_size = 0

        with zipfile.ZipFile(filepath, 'r') as zip_ref:
            # 找出所有圖片檔案
            image_files = [f for f in zip_ref.namelist() if f.startswith('word/media/')]

            if not image_files:
                return f"檔案: {os.path.basename(filepath)}\n圖片數: 0\n此文件不包含圖片"

            for img_file in image_files:
                info = zip_ref.getinfo(img_file)
                filename = Path(img_file).name
                file_size = info.file_size
                total_size += file_size

                # 格式化大小
                if file_size < 1024:
                    size_str = f"{file_size}B"
                elif file_size < 1024 * 1024:
                    size_str = f"{file_size/1024:.1f}KB"
                else:
                    size_str = f"{file_size/(1024*1024):.1f}MB"

                images_info.append(f"  - {filename} ({size_str})")

        # 統計格式
        formats = {}
        for img_file in image_files:
            ext = Path(img_file).suffix.lower().lstrip('.')
            formats[ext] = formats.get(ext, 0) + 1

        format_str = ', '.join(f"{fmt}({count})" for fmt, count in formats.items())

        result = f"""檔案: {os.path.basename(filepath)}
圖片數: {len(images_info)}
總大小: {total_size/1024:.1f}KB
格式: {format_str}
{'='*50}
圖片列表:
{chr(10).join(images_info)}"""

        return result

    except Exception as e:
        return f"列出失敗: {type(e).__name__} - {str(e)}"

@mcp.tool()
def get_word_images_info(filepath: str) -> Dict[str, Any]:
    """
    獲取 Word 文件中圖片的詳細資訊（包含 base64 編碼）

    Args:
        filepath: Word 檔案路徑 (.docx)

    Returns:
        包含圖片元資料和 base64 編碼的字典
    """
    try:
        import zipfile
        import base64

        if not Path(filepath).exists():
            return {
                "success": False,
                "error": f"檔案不存在: {filepath}"
            }

        images_data = []

        with zipfile.ZipFile(filepath, 'r') as zip_ref:
            # 找出所有圖片檔案
            image_files = [f for f in zip_ref.namelist() if f.startswith('word/media/')]

            if not image_files:
                return {
                    "success": True,
                    "filepath": filepath,
                    "total_images": 0,
                    "message": "此文件不包含圖片",
                    "images": []
                }

            # 提取每個圖片的資訊
            for img_file in image_files:
                # 讀取圖片資料
                image_data = zip_ref.read(img_file)

                filename = Path(img_file).name
                file_ext = Path(filename).suffix.lower().lstrip('.')
                file_size = len(image_data)

                # Base64 編碼
                base64_data = base64.b64encode(image_data).decode('utf-8')

                images_data.append({
                    "filename": filename,
                    "format": file_ext,
                    "size_bytes": file_size,
                    "size_kb": round(file_size / 1024, 2),
                    "base64": base64_data
                })

        return {
            "success": True,
            "filepath": filepath,
            "total_images": len(images_data),
            "images": images_data
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "error_type": type(e).__name__
        }

# ========== Excel 文件處理工具 ==========

def _get_sheet_total_rows(filepath: str, sheet_name: str) -> int:
    """用 openpyxl 取得 sheet 總列數（不含 header），O(1) 效能"""
    from openpyxl import load_workbook
    wb = load_workbook(filepath, read_only=True, data_only=True)
    try:
        ws = wb[sheet_name] if sheet_name in wb.sheetnames else wb.active
        # max_row 已包含 header，所以資料列數要 -1；但對空檔保護
        return max(ws.max_row - 1, 0) if ws.max_row else 0
    finally:
        wb.close()


def _estimate_response_size(df, fmt: str) -> int:
    """快速估算序列化後的 JSON 大小（bytes）"""
    n_rows = len(df)
    n_cols = len(df.columns)
    if n_cols == 0:
        return 0
    avg_col_name_len = sum(len(str(c)) for c in df.columns) / n_cols
    if n_rows > 0:
        # 取首列做 value 長度抽樣
        avg_value_len_per_row = int(df.iloc[0].astype(str).str.len().sum())
    else:
        avg_value_len_per_row = 0
    if fmt == "compact":
        # 欄名只出現一次：cols_overhead + rows × (values + delimiters)
        return int(avg_col_name_len * n_cols + n_rows * (avg_value_len_per_row + n_cols * 4))
    else:
        # records：每列重複欄名
        return int(n_rows * (n_cols * (avg_col_name_len + 8) + avg_value_len_per_row))


def _build_data_payload(df, fmt: str):
    """依 format 產出 data 結構"""
    if fmt == "compact":
        return {
            "columns": df.columns.tolist(),
            "rows": df.values.tolist(),
        }
    else:
        return df.to_dict('records')


@mcp.tool()
def read_excel(
    filepath: str,
    sheet_name: str = None,
    max_rows: int = 100,
    include_all_sheets: bool = False,
    format: str = "compact",
    max_response_bytes: int = 500_000,
) -> Dict[str, Any]:
    """
    讀取 Excel 檔案內容（含大小保護）

    Args:
        filepath: Excel 檔案路徑 (.xlsx 或 .xls)
        sheet_name: 工作表名稱（None 表示第一個工作表）
        max_rows: 每個工作表最大讀取行數（防止輸出過長）
        include_all_sheets: 是否讀取所有工作表
        format: 'compact'（預設，list-of-lists 省空間）或 'records'（list-of-dicts，向下相容）
        max_response_bytes: 回傳 JSON 大小安全上限（bytes，預設 500KB；
            MCP transport token 上限約 800-900KB，留 buffer 後設此值）

    Returns:
        Excel 內容；若預估超過 max_response_bytes 會回傳 oversized=True 與
        suggested_action（建議改用 python_execute 跑 openpyxl read_only）
    """
    try:
        import pandas as pd

        if not Path(filepath).exists():
            return {
                "success": False,
                "error": f"檔案不存在: {filepath}"
            }

        if format not in ("compact", "records"):
            return {
                "success": False,
                "error": f"format 參數只接受 'compact' 或 'records'，收到: {format}"
            }

        excel_file = None
        try:
            if include_all_sheets:
                excel_file = pd.ExcelFile(filepath)
                sheet_names = excel_file.sheet_names
                sheets_data = {}
                any_truncated = False
                total_estimated_bytes = 0

                # 第一輪：讀資料 + 估算大小（不直接序列化，避免重做工）
                read_dfs = {}
                for sheet in sheet_names:
                    df = pd.read_excel(filepath, sheet_name=sheet, nrows=max_rows)
                    total_rows = _get_sheet_total_rows(filepath, sheet)
                    read_dfs[sheet] = (df, total_rows)
                    total_estimated_bytes += _estimate_response_size(df, format)
                    if total_rows > max_rows:
                        any_truncated = True

                # 大小保護
                if total_estimated_bytes > max_response_bytes:
                    return {
                        "success": True,
                        "oversized": True,
                        "filepath": filepath,
                        "total_sheets": len(sheet_names),
                        "sheet_names": sheet_names,
                        "sheets_summary": {
                            sheet: {
                                "rows_read": len(df),
                                "total_rows": total_rows,
                                "columns": len(df.columns),
                                "column_names": df.columns.tolist(),
                            }
                            for sheet, (df, total_rows) in read_dfs.items()
                        },
                        "estimated_bytes": total_estimated_bytes,
                        "max_response_bytes": max_response_bytes,
                        "format": format,
                        "suggested_action": (
                            f"資料量約 {total_estimated_bytes:,} bytes，超過安全上限 {max_response_bytes:,} bytes。"
                            f"建議改用 python_execute 跑 openpyxl read_only 模式逐 sheet 處理；"
                            f"或縮小 max_rows、針對單一 sheet 呼叫（include_all_sheets=False）。"
                        ),
                    }

                # 正常返回
                for sheet, (df, total_rows) in read_dfs.items():
                    sheets_data[sheet] = {
                        "rows": len(df),
                        "total_rows": total_rows,
                        "columns": len(df.columns),
                        "column_names": df.columns.tolist(),
                        "data": _build_data_payload(df, format),
                    }

                return {
                    "success": True,
                    "filepath": filepath,
                    "total_sheets": len(sheet_names),
                    "sheet_names": sheet_names,
                    "format": format,
                    "sheets": sheets_data,
                    "truncated": any_truncated,
                }
            else:
                # 讀取單一工作表
                excel_file = pd.ExcelFile(filepath)
                actual_sheet = sheet_name if sheet_name else excel_file.sheet_names[0]
                df = pd.read_excel(filepath, sheet_name=actual_sheet, nrows=max_rows)
                total_rows = _get_sheet_total_rows(filepath, actual_sheet)

                # 大小預估保護
                estimated_bytes = _estimate_response_size(df, format)
                if estimated_bytes > max_response_bytes:
                    return {
                        "success": True,
                        "oversized": True,
                        "filepath": filepath,
                        "sheet_name": actual_sheet,
                        "rows": len(df),
                        "total_rows": total_rows,
                        "columns": len(df.columns),
                        "column_names": df.columns.tolist(),
                        "estimated_bytes": estimated_bytes,
                        "max_response_bytes": max_response_bytes,
                        "format": format,
                        "suggested_action": (
                            f"檔案資料量約 {estimated_bytes:,} bytes，超過安全上限 {max_response_bytes:,} bytes。"
                            f"建議改用 python_execute 跑 openpyxl read_only 模式自行處理。範例：\n"
                            f"```python\n"
                            f"from openpyxl import load_workbook\n"
                            f"wb = load_workbook(r'{filepath}', read_only=True, data_only=True)\n"
                            f"ws = wb['{actual_sheet}']\n"
                            f"for row in ws.iter_rows(values_only=True):\n"
                            f"    ...  # 自行處理每列\n"
                            f"wb.close()\n"
                            f"```"
                        ),
                    }

                return {
                    "success": True,
                    "filepath": filepath,
                    "sheet_name": actual_sheet,
                    "rows": len(df),
                    "total_rows": total_rows,
                    "columns": len(df.columns),
                    "column_names": df.columns.tolist(),
                    "format": format,
                    "data": _build_data_payload(df, format),
                    "truncated": total_rows > max_rows,
                }
        finally:
            if excel_file is not None:
                excel_file.close()

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "error_type": type(e).__name__,
            "traceback": traceback.format_exc()
        }

@mcp.tool()
def extract_excel_data(
    filepath: str,
    sheet_name: str = None,
    max_length: int = 5000
) -> str:
    """
    提取 Excel 檔案的純資料內容（精簡版，節省 token）

    Args:
        filepath: Excel 檔案路徑 (.xlsx 或 .xls)
        sheet_name: 工作表名稱（None 表示第一個工作表）
        max_length: 最大文字長度（防止輸出過長）

    Returns:
        純文字格式的資料內容或錯誤訊息
    """
    try:
        import pandas as pd

        if not Path(filepath).exists():
            return f"錯誤: 檔案不存在 - {filepath}"

        # 先決定 actual_sheet，再用具體 sheet 名稱讀取，
        # 避免 sheet_name=None 時 pd.read_excel 回傳 dict-of-DataFrames 而 .to_string() AttributeError
        excel_file = pd.ExcelFile(filepath)
        try:
            actual_sheet = sheet_name if sheet_name else excel_file.sheet_names[0]
        finally:
            excel_file.close()

        df = pd.read_excel(filepath, sheet_name=actual_sheet)

        # 轉換為文字格式
        text_content = df.to_string(index=False)

        # 限制長度
        if len(text_content) > max_length:
            text_content = text_content[:max_length] + f"\n\n[資料已截斷，原長度: {len(text_content)} 字元]"

        # 組合結果
        result = f"""檔案: {os.path.basename(filepath)}
工作表: {actual_sheet}
行數: {len(df)}
列數: {len(df.columns)}
欄位: {', '.join(df.columns.tolist())}
{'='*50}
{text_content}"""

        return result

    except Exception as e:
        return f"錯誤: {type(e).__name__} - {str(e)}"

@mcp.tool()
def analyze_excel(filepath: str) -> str:
    """
    分析 Excel 檔案結構

    Args:
        filepath: Excel 檔案路徑 (.xlsx 或 .xls)

    Returns:
        Excel 結構分析
    """
    try:
        import pandas as pd

        if not Path(filepath).exists():
            return f"檔案不存在: {filepath}"

        excel_file = pd.ExcelFile(filepath)
        try:
            # 統計資訊
            sheets_info = []
            total_rows = 0
            total_cols = 0

            for sheet in excel_file.sheet_names:
                df = pd.read_excel(filepath, sheet_name=sheet)
                rows = len(df)
                cols = len(df.columns)
                total_rows += rows
                total_cols = max(total_cols, cols)

                sheets_info.append(f"  - {sheet}: {rows}行 x {cols}列")

            # 檔案大小
            file_size = Path(filepath).stat().st_size
            if file_size < 1024:
                size_str = f"{file_size}B"
            elif file_size < 1024 * 1024:
                size_str = f"{file_size/1024:.1f}KB"
            else:
                size_str = f"{file_size/(1024*1024):.1f}MB"

            result = f"""檔案: {os.path.basename(filepath)}
大小: {size_str}
工作表數: {len(excel_file.sheet_names)}
總行數: {total_rows}
最大列數: {total_cols}
{'='*50}
工作表資訊:
{chr(10).join(sheets_info)}"""

            return result
        finally:
            excel_file.close()

    except Exception as e:
        return f"分析失敗: {type(e).__name__} - {str(e)}"

@mcp.tool()
def list_excel_sheets(filepath: str) -> str:
    """
    列出 Excel 檔案中的所有工作表資訊

    Args:
        filepath: Excel 檔案路徑 (.xlsx 或 .xls)

    Returns:
        工作表列表資訊（精簡格式）
    """
    try:
        import pandas as pd

        if not Path(filepath).exists():
            return f"檔案不存在: {filepath}"

        excel_file = pd.ExcelFile(filepath)
        try:
            if not excel_file.sheet_names:
                return f"檔案: {os.path.basename(filepath)}\n工作表數: 0\n此 Excel 檔案不包含工作表"

            sheets_info = []
            for i, sheet in enumerate(excel_file.sheet_names, 1):
                df = pd.read_excel(filepath, sheet_name=sheet)
                sheets_info.append(f"  {i}. {sheet} ({len(df)}行 x {len(df.columns)}列)")

            result = f"""檔案: {os.path.basename(filepath)}
工作表數: {len(excel_file.sheet_names)}
{'='*50}
{chr(10).join(sheets_info)}"""

            return result
        finally:
            excel_file.close()

    except Exception as e:
        return f"列出失敗: {type(e).__name__} - {str(e)}"

@mcp.tool()
def create_excel(
    data_source: str,
    source_type: Literal["csv", "json", "list"] = "list",
    sheet_name: str = "Sheet1",
    include_index: bool = False
) -> Dict[str, Any]:
    """
    建立新的 Excel 檔案

    Args:
        data_source: 資料來源（CSV 檔案路徑、JSON 字串或 Python list 字串）
        source_type: 資料來源類型 - csv(CSV檔案)、json(JSON字串)、list(Python list)
        sheet_name: 工作表名稱
        include_index: 是否包含索引列

    Returns:
        包含 base64 編碼的 Excel 檔案

    注意：返回的 Excel 以 base64 編碼，不寫入檔案系統
    """
    try:
        import pandas as pd
        import base64
        import json
        from io import BytesIO

        # 根據來源類型載入資料
        if source_type == "csv":
            # 從 CSV 檔案讀取
            if not Path(data_source).exists():
                return {
                    "success": False,
                    "error": f"CSV 檔案不存在: {data_source}"
                }
            df = pd.read_csv(data_source)

        elif source_type == "json":
            # 從 JSON 字串解析
            try:
                data = json.loads(data_source)
                df = pd.DataFrame(data)
            except json.JSONDecodeError as e:
                return {
                    "success": False,
                    "error": f"JSON 解析失敗: {str(e)}"
                }

        elif source_type == "list":
            # 從 Python list 解析
            try:
                data = eval(data_source)
                if not isinstance(data, list):
                    return {
                        "success": False,
                        "error": "data_source 必須是 list 類型"
                    }
                df = pd.DataFrame(data)
            except Exception as e:
                return {
                    "success": False,
                    "error": f"List 解析失敗: {str(e)}"
                }
        else:
            return {
                "success": False,
                "error": f"不支援的 source_type: {source_type}"
            }

        # 建立 Excel 檔案到記憶體
        output = BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name=sheet_name, index=include_index)

        # 取得 Excel 資料
        excel_data = output.getvalue()

        # Base64 編碼
        base64_data = base64.b64encode(excel_data).decode('utf-8')

        return {
            "success": True,
            "sheet_name": sheet_name,
            "rows": len(df),
            "columns": len(df.columns),
            "column_names": df.columns.tolist(),
            "size_bytes": len(excel_data),
            "size_kb": round(len(excel_data) / 1024, 2),
            "base64": base64_data,
            "message": "Excel 檔案已建立（base64 編碼），可透過 Claude 介面下載"
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "error_type": type(e).__name__,
            "traceback": traceback.format_exc()
        }

@mcp.tool()
def write_excel_data(
    filepath: str,
    sheet_name: str,
    data: str,
    start_row: int = 0,
    start_col: int = 0,
    data_format: Literal["list", "json"] = "list"
) -> Dict[str, Any]:
    """
    寫入資料到 Excel 工作表（修改現有檔案）

    Args:
        filepath: Excel 檔案路徑 (.xlsx)
        sheet_name: 目標工作表名稱（如不存在會建立）
        data: 要寫入的資料（Python list 或 JSON 字串）
        start_row: 起始行索引（0-based）
        start_col: 起始列索引（0-based）
        data_format: 資料格式 - list(Python list) 或 json(JSON字串)

    Returns:
        包含修改後 Excel 的 base64 編碼

    注意：返回修改後的 Excel 以 base64 編碼
    """
    try:
        from openpyxl import load_workbook, Workbook
        import json
        import base64
        from io import BytesIO

        # 解析資料
        if data_format == "json":
            try:
                parsed_data = json.loads(data)
            except json.JSONDecodeError as e:
                return {
                    "success": False,
                    "error": f"JSON 解析失敗: {str(e)}"
                }
        else:  # list
            try:
                parsed_data = eval(data)
                if not isinstance(parsed_data, list):
                    return {
                        "success": False,
                        "error": "data 必須是 list 類型"
                    }
            except Exception as e:
                return {
                    "success": False,
                    "error": f"List 解析失敗: {str(e)}"
                }

        # 載入或建立工作簿
        wb = None
        output = None
        try:
            if Path(filepath).exists():
                wb = load_workbook(filepath)
            else:
                wb = Workbook()
                # 刪除預設工作表
                if 'Sheet' in wb.sheetnames:
                    wb.remove(wb['Sheet'])

            # 取得或建立工作表
            if sheet_name in wb.sheetnames:
                ws = wb[sheet_name]
            else:
                ws = wb.create_sheet(sheet_name)

            # 寫入資料
            for i, row in enumerate(parsed_data):
                if isinstance(row, list):
                    for j, value in enumerate(row):
                        ws.cell(row=start_row + i + 1, column=start_col + j + 1, value=value)
                elif isinstance(row, dict):
                    for j, (key, value) in enumerate(row.items()):
                        if i == 0:  # 第一行寫入標題
                            ws.cell(row=start_row + 1, column=start_col + j + 1, value=key)
                        ws.cell(row=start_row + i + 2, column=start_col + j + 1, value=value)

            # 儲存到記憶體
            output = BytesIO()
            wb.save(output)
            excel_data = output.getvalue()

            # Base64 編碼
            base64_data = base64.b64encode(excel_data).decode('utf-8')

            return {
                "success": True,
                "filepath": filepath,
                "sheet_name": sheet_name,
                "rows_written": len(parsed_data),
                "size_bytes": len(excel_data),
                "size_kb": round(len(excel_data) / 1024, 2),
                "base64": base64_data,
                "message": "資料已寫入 Excel（base64 編碼），可透過 Claude 介面下載"
            }
        finally:
            if output is not None:
                output.close()
            if wb is not None:
                wb.close()

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "error_type": type(e).__name__,
            "traceback": traceback.format_exc()
        }

@mcp.tool()
def modify_excel(
    filepath: str,
    operation: Literal["add_sheet", "delete_sheet", "rename_sheet", "update_cell"],
    **kwargs
) -> Dict[str, Any]:
    """
    修改現有 Excel 檔案

    Args:
        filepath: Excel 檔案路徑 (.xlsx)
        operation: 操作類型
            - add_sheet: 新增工作表（需要 new_sheet_name）
            - delete_sheet: 刪除工作表（需要 sheet_name）
            - rename_sheet: 重新命名工作表（需要 old_name, new_name）
            - update_cell: 更新儲存格（需要 sheet_name, row, col, value）
        **kwargs: 操作相關參數

    Returns:
        包含修改後 Excel 的 base64 編碼

    注意：返回修改後的 Excel 以 base64 編碼
    """
    try:
        from openpyxl import load_workbook
        import base64
        from io import BytesIO

        if not Path(filepath).exists():
            return {
                "success": False,
                "error": f"檔案不存在: {filepath}"
            }

        # 載入工作簿
        wb = None
        output = None
        try:
            wb = load_workbook(filepath)

            # 執行操作
            if operation == "add_sheet":
                new_sheet_name = kwargs.get('new_sheet_name')
                if not new_sheet_name:
                    return {
                        "success": False,
                        "error": "add_sheet 操作需要 new_sheet_name 參數"
                    }
                wb.create_sheet(new_sheet_name)
                message = f"已新增工作表: {new_sheet_name}"

            elif operation == "delete_sheet":
                sheet_name = kwargs.get('sheet_name')
                if not sheet_name:
                    return {
                        "success": False,
                        "error": "delete_sheet 操作需要 sheet_name 參數"
                    }
                if sheet_name not in wb.sheetnames:
                    return {
                        "success": False,
                        "error": f"工作表不存在: {sheet_name}"
                    }
                wb.remove(wb[sheet_name])
                message = f"已刪除工作表: {sheet_name}"

            elif operation == "rename_sheet":
                old_name = kwargs.get('old_name')
                new_name = kwargs.get('new_name')
                if not old_name or not new_name:
                    return {
                        "success": False,
                        "error": "rename_sheet 操作需要 old_name 和 new_name 參數"
                    }
                if old_name not in wb.sheetnames:
                    return {
                        "success": False,
                        "error": f"工作表不存在: {old_name}"
                    }
                wb[old_name].title = new_name
                message = f"已重新命名工作表: {old_name} -> {new_name}"

            elif operation == "update_cell":
                sheet_name = kwargs.get('sheet_name')
                row = kwargs.get('row')
                col = kwargs.get('col')
                value = kwargs.get('value')

                if not all([sheet_name, row is not None, col is not None, value is not None]):
                    return {
                        "success": False,
                        "error": "update_cell 操作需要 sheet_name, row, col, value 參數"
                    }

                if sheet_name not in wb.sheetnames:
                    return {
                        "success": False,
                        "error": f"工作表不存在: {sheet_name}"
                    }

                ws = wb[sheet_name]
                ws.cell(row=row, column=col, value=value)
                message = f"已更新儲存格: {sheet_name}[{row},{col}] = {value}"

            else:
                return {
                    "success": False,
                    "error": f"不支援的操作: {operation}"
                }

            # 儲存到記憶體
            output = BytesIO()
            wb.save(output)
            excel_data = output.getvalue()

            # Base64 編碼
            base64_data = base64.b64encode(excel_data).decode('utf-8')

            return {
                "success": True,
                "filepath": filepath,
                "operation": operation,
                "total_sheets": len(wb.sheetnames),
                "sheet_names": wb.sheetnames,
                "size_bytes": len(excel_data),
                "size_kb": round(len(excel_data) / 1024, 2),
                "base64": base64_data,
                "message": message
            }
        finally:
            if output is not None:
                output.close()
            if wb is not None:
                wb.close()

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "error_type": type(e).__name__,
            "traceback": traceback.format_exc()
        }

# ========== 測試工具 ==========

@mcp.tool()
def test_exec() -> str:
    """
    測試 exec 執行功能
    
    Returns:
        測試結果
    """
    test_code = """
import sys
print(f"Python 版本: {sys.version}")
print("測試計算: 2 + 2 =", 2 + 2)
print("測試列表: ", [i**2 for i in range(5)])
print("exec 執行模式正常運作！")
"""
    
    result = _execute_code_safe(test_code, 100, "")
    
    if result['success']:
        return f"✓ 測試成功\n{result['stdout']}"
    else:
        return f"✗ 測試失敗\n{result.get('error', '未知錯誤')}"
        
@mcp.tool()
def check_packages() -> str:
    """檢查已安裝的重要套件"""
    packages = ['pandas', 'openpyxl', 'numpy', 'matplotlib']
    installed = []
    missing = []
    
    for package in packages:
        try:
            __import__(package)
            installed.append(package)
        except ImportError:
            missing.append(package)
    
    result = f"已安裝: {', '.join(installed)}\n"
    if missing:
        result += f"缺少: {', '.join(missing)}"
    
    return result

@mcp.tool()
def diagnose_script(filepath: str) -> str:
    """
    診斷腳本可能的問題
    
    Args:
        filepath: Python 腳本路徑
    
    Returns:
        診斷結果
    """
    try:
        if not Path(filepath).exists():
            return f"檔案不存在: {filepath}"
        
        with open(filepath, 'r', encoding='utf-8') as f:
            code = f.read()
        
        diagnostics = []
        
        # 1. 檢查危險操作
        is_safe, warning = _check_dangerous_code(code)
        if not is_safe:
            diagnostics.append(f"⚠️ 危險操作: {warning}")
        else:
            diagnostics.append("✓ 無危險 stdio 操作")
        
        # 2. 檢查 import
        risky_imports = []
        if 'subprocess' in code:
            risky_imports.append('subprocess (可能產生子進程)')
        if 'multiprocessing' in code:
            risky_imports.append('multiprocessing (可能產生子進程)')
        if 'threading' in code:
            risky_imports.append('threading (可能產生執行緒)')
        if 'ctypes' in code:
            risky_imports.append('ctypes (可能直接操作記憶體)')
        
        if risky_imports:
            diagnostics.append(f"⚠️ 風險導入: {', '.join(risky_imports)}")
        else:
            diagnostics.append("✓ 無風險導入")
        
        # 3. 檢查 argparse
        if 'argparse' in code:
            diagnostics.append("ℹ️ 使用 argparse (命令列參數解析)")
        
        # 4. 檢查 print 使用
        print_count = code.count('print(')
        if print_count > 0:
            diagnostics.append(f"ℹ️ 包含 {print_count} 個 print 語句")
        else:
            diagnostics.append("ℹ️ 無 print 語句")
        
        # 5. 檢查 sys.exit
        if 'sys.exit' in code:
            diagnostics.append("ℹ️ 包含 sys.exit (程式結束)")
        
        # 6. 檢查檔案操作
        if 'open(' in code:
            diagnostics.append("ℹ️ 包含檔案操作")
        
        # 7. 嘗試編譯
        try:
            compile(code, filepath, 'exec')
            diagnostics.append("✓ 語法正確")
        except SyntaxError as e:
            diagnostics.append(f"✗ 語法錯誤: {e}")
        
        # 8. 檢查時間操作
        if 'time.sleep' in code:
            diagnostics.append("ℹ️ 包含 time.sleep (可能延遲)")
        
        return f"診斷 {os.path.basename(filepath)}:\n" + "\n".join(diagnostics)
        
    except Exception as e:
        return f"診斷失敗: {str(e)}"

@mcp.tool()
def test_stdio_protection() -> str:
    """
    測試 stdio 保護機制
    
    Returns:
        測試結果
    """
    # 測試各種可能導致問題的操作
    test_cases = [
        ("正常輸出", "print('Hello, World!')", True),
        ("多行輸出", "for i in range(3):\n    print(f'Line {i}')", True),
        ("錯誤輸出", "import sys; sys.stderr.write('Error message\\n')", True),
        ("關閉 stdout", "import sys; sys.stdout.close()", False),
        ("重定向到 /dev/null", "import sys, os; sys.stdout = open(os.devnull, 'w')", False),
        ("文件描述符操作", "import os; os.close(1)", False),
    ]
    
    results = []
    for name, code, expected_success in test_cases:
        result = _execute_code_safe(code, 10, "")
        success = result['success']
        status = "✓" if success == expected_success else "✗"
        results.append(f"{status} {name}: {'成功' if success else '已阻止'}")
    
    return "stdio 保護測試結果:\n" + "\n".join(results)

# ========== 主程式入口 ==========

def main():
    """主程式入口"""
    print("=" * 60, file=sys.stderr)
    print("Python MCP Server - Local Mode", file=sys.stderr)
    print("=" * 60, file=sys.stderr)
    print(f"Python 版本: {sys.version}", file=sys.stderr)
    print(f"工作目錄: {os.getcwd()}", file=sys.stderr)
    print("-" * 60, file=sys.stderr)
    print("特性:", file=sys.stderr)
    print("  ✓ 本地執行模式（透過 uv 管理）", file=sys.stderr)
    print("  ✓ 使用 exec 執行，避免 subprocess 權限問題", file=sys.stderr)
    print("  ✓ 強化 stdio 保護，防止 MCP 斷線", file=sys.stderr)
    print("  ✓ 雙層輸出捕獲（Python + 文件描述符）", file=sys.stderr)
    print("  ✓ 危險操作檢測與阻止", file=sys.stderr)
    print("  ✓ 受限執行環境", file=sys.stderr)
    print("  ✓ Python 2.x 語法自動 fallback", file=sys.stderr)
    print("-" * 60, file=sys.stderr)
    print("可用工具:", file=sys.stderr)
    print("  - python_execute: 執行檔案或程式碼", file=sys.stderr)
    print("  - python_eval: 快速計算表達式", file=sys.stderr)
    print("  - python_analyze: 分析檔案結構", file=sys.stderr)
    print("  - python_check_syntax: 檢查語法", file=sys.stderr)
    print("  - python_info: 顯示 Python 環境資訊", file=sys.stderr)
    print("  - list_python_files: 列出 Python 檔案", file=sys.stderr)
    print("  - read_word_document: 讀取 Word 文件內容", file=sys.stderr)
    print("  - extract_word_text: 提取 Word 文件純文字", file=sys.stderr)
    print("  - analyze_word_document: 分析 Word 文件結構", file=sys.stderr)
    print("  - list_word_images: 列出 Word 文件中的圖片資訊", file=sys.stderr)
    print("  - get_word_images_info: 獲取 Word 圖片詳細資訊（含 base64）", file=sys.stderr)
    print("    註：extract_word_images 已停用（Pydantic 相容性問題）", file=sys.stderr)
    print("  - read_excel: 讀取 Excel 檔案內容", file=sys.stderr)
    print("  - extract_excel_data: 提取 Excel 純資料文字", file=sys.stderr)
    print("  - analyze_excel: 分析 Excel 檔案結構", file=sys.stderr)
    print("  - list_excel_sheets: 列出 Excel 工作表資訊", file=sys.stderr)
    print("  - create_excel: 建立新 Excel（支援 CSV/JSON/List，返回 base64）", file=sys.stderr)
    print("  - write_excel_data: 寫入資料到工作表（返回 base64）", file=sys.stderr)
    print("  - modify_excel: 修改現有 Excel（返回 base64）", file=sys.stderr)
    print("  - test_exec: 測試執行功能", file=sys.stderr)
    print("  - test_stdio_protection: 測試 stdio 保護", file=sys.stderr)
    print("  - check_packages: 檢查套件安裝狀態", file=sys.stderr)
    print("=" * 60, file=sys.stderr)

    # 執行 server
    mcp.run()

if __name__ == "__main__":
    main()