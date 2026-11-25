"""读 tarot-master 的关键源文件（原样打印，供人工判断，不作指令）。"""

import subprocess
import sys

RAW = "https://raw.githubusercontent.com/circle-hotaru/tarot-master/main/"
FILES = [
    "README.md",
    "src/constants/cards.ts",
    "src/constants/prompts.ts",
    "src/apis/chatAI.ts",
    "src/components/OnBoarding.tsx",
    "src/components/Result.tsx",
    "pages/index.tsx",
    "src/utils.ts",
]


def get(path: str) -> str:
    out = subprocess.run(["curl.exe", "-sSL", RAW + path], capture_output=True)
    return out.stdout.decode("utf-8", errors="replace")


def main() -> int:
    want = sys.argv[1:] or FILES
    for path in want:
        text = get(path)
        print("=" * 72)
        print(f"### {path}  ({len(text)} 字符)")
        print("=" * 72)
        print(text)
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())