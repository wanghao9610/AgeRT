"""Public re-exports of declarative configuration dataclasses across AgeRT.

Each dataclass mirrors the constructor parameters of its corresponding runtime
component (models, loops, contexts, hooks, plugins, and application front-ends).
Polymorphic configuration slots (such as ``AgentConfig.model`` and
``SandboxPluginConfig.sandbox``) accept plain dictionaries at runtime; calling
``to_dict()`` on the outermost config converts nested dataclasses into dicts
ready for registry instantiation::

    Agent.build(AgentConfig(model=VLLMModelConfig(model="m")).to_dict())

Dependency constraint: ``agert.core`` must never import ``agert.configs``
because re-exporting plugin configurations here pulls in plugin modules (for
example ``agert.plugins.mcp`` for ``MCPServer``), which would create circular
imports.
"""

from .agent import AgentConfig
from .cli import CLIConfig, CLIPluginConfig
from .context import CompactContextConfig, FullContextConfig, WindowContextConfig
from .hook import BudgetHookConfig, TraceHookConfig
from .loop import PlanLoopConfig, ReactLoopConfig
from .mcp import MCPConfig, MCPPluginConfig
from .media import MediaPluginConfig
from .memory import DictMemoryConfig, MemoryPluginConfig, VectorMemoryConfig
from .model import (
    ClaudeModelConfig,
    DeepSeekModelConfig,
    DoubaoModelConfig,
    GeminiModelConfig,
    GLMModelConfig,
    GrokModelConfig,
    HunyuanModelConfig,
    KimiModelConfig,
    MiniMaxModelConfig,
    MistralModelConfig,
    MockModelConfig,
    OpenAIModelConfig,
    QwenModelConfig,
    ResponsesModelConfig,
    ServedModelConfig,
    SGLangModelConfig,
    VLLMModelConfig,
)
from .parser import HermesParserConfig, ParserPluginConfig, QwenParserConfig
from .replay import ReplayPluginConfig
from .sandbox import DockerSandboxConfig, LocalSandboxConfig, SandboxPluginConfig
from .search import LocalSearchConfig, SearchPluginConfig
from .skill import SkillPluginConfig
from .subagent import SubagentPluginConfig
from .tool import (
    BashToolConfig,
    EditFileToolConfig,
    PythonToolConfig,
    ReadDocumentToolConfig,
    ReadFileToolConfig,
    ReadImageToolConfig,
    ReadVideoToolConfig,
    ToolPluginConfig,
    WriteFileToolConfig,
)
from .web import WebConfig

# Sorted public configuration surface for ``from agert.configs import *``.
__all__ = [
    "AgentConfig",
    "BashToolConfig",
    "BudgetHookConfig",
    "CLIConfig",
    "CLIPluginConfig",
    "ClaudeModelConfig",
    "CompactContextConfig",
    "DeepSeekModelConfig",
    "DictMemoryConfig",
    "DockerSandboxConfig",
    "DoubaoModelConfig",
    "EditFileToolConfig",
    "FullContextConfig",
    "GLMModelConfig",
    "GeminiModelConfig",
    "GrokModelConfig",
    "HermesParserConfig",
    "HunyuanModelConfig",
    "KimiModelConfig",
    "LocalSandboxConfig",
    "LocalSearchConfig",
    "MCPConfig",
    "MCPPluginConfig",
    "MediaPluginConfig",
    "MemoryPluginConfig",
    "MiniMaxModelConfig",
    "MistralModelConfig",
    "MockModelConfig",
    "OpenAIModelConfig",
    "ParserPluginConfig",
    "PlanLoopConfig",
    "PythonToolConfig",
    "QwenModelConfig",
    "QwenParserConfig",
    "ReactLoopConfig",
    "ReadDocumentToolConfig",
    "ReadFileToolConfig",
    "ReadImageToolConfig",
    "ReadVideoToolConfig",
    "ReplayPluginConfig",
    "ResponsesModelConfig",
    "SGLangModelConfig",
    "SandboxPluginConfig",
    "SearchPluginConfig",
    "ServedModelConfig",
    "SkillPluginConfig",
    "SubagentPluginConfig",
    "ToolPluginConfig",
    "TraceHookConfig",
    "VLLMModelConfig",
    "VectorMemoryConfig",
    "WebConfig",
    "WindowContextConfig",
    "WriteFileToolConfig",
]
