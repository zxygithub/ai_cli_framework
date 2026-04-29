"""Setup script for AI CLI Framework."""

from setuptools import setup, find_packages

setup(
    name="ai-cli-framework",
    version="1.0.0",
    description="Interactive LLM and Agent terminal interface",
    author="AI CLI Framework",
    packages=find_packages(where="src"),
    package_dir={"": "src"},
    install_requires=[
        "click>=8.1.0",
        "rich>=13.0.0",
        "openai>=1.0.0",
        "pyyaml>=6.0",
        "httpx>=0.25.0",
    ],
    entry_points={
        "console_scripts": [
            "ai-cli=ai_cli_framework.cli:main",
        ],
    },
    python_requires=">=3.10",
)
