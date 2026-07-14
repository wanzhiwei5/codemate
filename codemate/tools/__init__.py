"""内置工具注册"""
from .edit_file import edit_file_tool
from .list_files import list_files_tool
from .read_file import read_file_tool
from .run_command import run_command_tool
from .search_code import search_code_tool

BUILTIN_TOOLS = [
    read_file_tool,
    edit_file_tool,
    search_code_tool,
    list_files_tool,
    run_command_tool,
]
