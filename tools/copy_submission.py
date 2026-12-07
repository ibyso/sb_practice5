"""제출 문서 원본을 submission/ 폴더로 복사하고 상대 링크를 새 위치 기준으로 고친다.

원본(루트 readMe.Md, docs/10~13)을 고친 뒤 실행한다. DB·비밀값에 접근하지 않는다.
실행: cd backend && uv run python ../tools/copy_submission.py
"""
import re, sys, pathlib

# 저장소 루트(인자를 주면 그 경로)
root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent
sub = root / "submission"
# 원본 경로 → 복사본 경로
mapping = {
    "readMe.Md": "01_readMe/readMe.Md",
    "docs/10_requirements.md": "02_요구사항_정의서/요구사항_정의서.md",
    "docs/11_api_spec.md": "03_API_명세서/API_명세서.md",
    "docs/12_table_spec.md": "04_테이블_정의서/테이블_정의서.md",
    "docs/13_architecture.md": "05_아키텍처_구성도/아키텍처_구성도.md",
}
link_re = re.compile(r"\]\(([^)#\s]+)(#[^)]*)?\)")

for src_rel, dst_rel in mapping.items():
    src = root / src_rel
    dst = sub / dst_rel
    text = src.read_text(encoding="utf-8")

    def fix(m):
        target, anchor = m.group(1), m.group(2) or ""
        if re.match(r"^[a-z]+:", target):
            return m.group(0)
        abs_t = (src.parent / target).resolve()
        rel_root = abs_t.relative_to(root.resolve()).as_posix()
        if rel_root in mapping:  # 다른 제출 문서는 복사본으로
            new = "../" + mapping[rel_root]
        elif rel_root.startswith("submission/"):
            new = "../" + rel_root[len("submission/"):]
        else:  # 그 밖의 파일은 원본 위치로
            new = "../../" + rel_root
        return f"]({new}{anchor})"

    out = link_re.sub(fix, text)
    note = f"<!-- 원본: {src_rel} 의 복사본입니다. 원본을 고친 뒤 다시 복사합니다. -->\n"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(note + out, encoding="utf-8", newline="")
    print(f"{src_rel} -> submission/{dst_rel}")
