from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from model_guard.config import Settings
from model_guard.storage import RunStore

st.set_page_config(page_title="Model Regression Guard", page_icon="🛡️", layout="wide")
st.title("🛡️ Model Regression Guard")
st.caption("CI/CD-style quality gates for prompts and model changes")

settings = Settings()
store = RunStore(settings.database_path)

with st.sidebar:
    st.header("Run an evaluation")
    prompts = sorted(Path("prompts").glob("*.yaml"))
    prompt = st.selectbox("Prompt", prompts, format_func=lambda path: path.name)
    provider = st.selectbox("Provider", ["rules", "ollama", "openai"])
    model_default = {
        "rules": "deterministic-rules-v1",
        "ollama": "llama3.2:3b",
        "openai": "gpt-4o-mini",
    }[provider]
    model = st.text_input("Model", value=model_default)
    judge = st.selectbox("Summary judge", ["lexical", "ollama", "openai"])
    if st.button("Run evaluation", type="primary", use_container_width=True):
        command = [
            sys.executable,
            "-m",
            "model_guard.cli",
            "run",
            "--prompt",
            str(prompt),
            "--provider",
            provider,
            "--model",
            model,
            "--judge",
            judge,
        ]
        with st.spinner("Evaluating 52 golden cases…"):
            result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode in (0, 2):
            st.success("Evaluation complete")
            st.rerun()
        else:
            st.error(result.stderr or result.stdout)
    st.divider()
    st.caption("OpenAI mode requires `OPENAI_API_KEY`. Rules mode is free and deterministic.")

runs = store.list(limit=50)
if not runs:
    st.info("No runs yet. Select a prompt in the sidebar and run the free rules evaluation.")
    st.stop()

selected_id = st.selectbox(
    "Run",
    [run.run_id for run in runs],
    format_func=lambda run_id: next(
        f"{run.prompt_version} · {run.pass_rate:.1%} · {run.created_at:%Y-%m-%d %H:%M}"
        for run in runs
        if run.run_id == run_id
    ),
)
run = next(item for item in runs if item.run_id == selected_id)
previous = next((item for item in runs if item.created_at < run.created_at), None)
delta = run.pass_rate - previous.pass_rate if previous else 0.0

cols = st.columns(5)
cols[0].metric("Pass rate", f"{run.pass_rate:.1%}", f"{delta:+.1%}")
cols[1].metric("Passed", f"{run.passed_cases}/{run.total_cases}")
cols[2].metric("Summary relevance", f"{run.mean_summary_score:.2f}/5")
cols[3].metric("Mean latency", f"{run.mean_latency_ms:.0f} ms")
cols[4].metric("Tokens", run.total_input_tokens + run.total_output_tokens)

st.subheader("Category accuracy")
st.bar_chart(run.category_accuracy, horizontal=True)

tab_failures, tab_all, tab_report = st.tabs(["Failures", "All cases", "HTML report"])
with tab_failures:
    failures = [result for result in run.results if not result.passed]
    if not failures:
        st.success("No failing cases")
    for result in failures:
        with st.expander(f"{result.case_id} · expected {result.expected.category}"):
            st.write(result.email)
            left, right = st.columns(2)
            left.markdown("**Expected**")
            left.json(result.expected.model_dump(mode="json"))
            right.markdown("**Actual**")
            right.json(
                result.actual.model_dump(mode="json") if result.actual else {"error": result.error}
            )
            st.caption(f"Summary score {result.summary_score:.2f}/5 · {result.latency_ms:.0f} ms")
with tab_all:
    st.dataframe(
        [
            {
                "case": result.case_id,
                "expected": result.expected.category,
                "actual": result.actual.category if result.actual else "error",
                "category_match": result.category_match,
                "summary_score": result.summary_score,
                "passed": result.passed,
                "latency_ms": round(result.latency_ms, 1),
            }
            for result in run.results
        ],
        use_container_width=True,
        hide_index=True,
    )
with tab_report:
    report = settings.report_dir / f"{run.run_id}.html"
    if report.exists():
        components.html(report.read_text(encoding="utf-8"), height=900, scrolling=True)
    else:
        st.warning("No HTML report exists for this run.")

st.caption(f"Database: {settings.database_path} · Process: {os.getpid()}")
