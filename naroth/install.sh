#!/usr/bin/env bash
set -euo pipefail
src="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
app="$HOME/.local/share/seth-native-v49/app"
state="${SETH_NATIVE_HOME:-$HOME/.local/share/seth-native}"
mkdir -p "$app" "$state" "$HOME/.local/bin" "$app/seed"
install -m 600 "$src/seed/latest.pt" "$app/seed/latest.pt"
 install -m 600 "$src/seed/reading.pt" "$app/seed/reading.pt"
install -m 644 "$src/"{acorn.py,build_report.py,report_bridge.py,project_structure.py,collaboration_dashboard.py,crash_frames.py,project_logs.py,second_session.py,first_session.py,flow_brief.py,function_flow.py,reading_trace.py,code_reading.py,calculation_audit.py,calculation_practice.py,calculation_exercise.py,calculation_construct.py,calculation_review.py,self_feedback.py,self_handoff.py,lesson_memory.py,arithmetic_lessons.py,repair_review.py,repair.py,self_verify.py,self_plan.py,self_dossier.py,synthesis.py,reference_transfer.py,adaptive.py,intelligence.py,atlas.py,self_review.py,batch_decode.py,balanced.py,settings.py,hardware.py,runtime_profile.py,fast_decode.py,native.py,develop.py,focus.py,waypoints.py,grounded.py,task_memory.py,topics.py,workflow.py,development.py,behavior.py,wiki.py,topic_ground.py,benchmark.py,strength_benchmark.py,retrieval_benchmark.py,retrieval_curriculum.py,retrieval-train.jsonl,retrieval-validation.jsonl,copy-validation.jsonl} "$app/"
install -m 644 "${src}/"test_*.py "${src}/tests/"test_*.py "$src/"{compare17.py,synthesis_benchmark.py,pair_demo30.py,exercise_demo33.py,loop_review32.py} "$app/"
if [[ "${SETH_USE_SYSTEM_PYTHON:-0}" == 1 ]]; then
  py="$(command -v python3)"
  "$py" -c 'import torch; assert hasattr(torch.nn.functional,"scaled_dot_product_attention")'
  printf '%s\n' "$py" > "$app/.system-python"
else
  python3 -m venv "$app/.venv"
  if ! "$app/.venv/bin/python" -c 'import numpy' >/dev/null 2>&1; then
    "$app/.venv/bin/python" -m pip install 'numpy>=1.26,<3'
  fi
  if ! "$app/.venv/bin/python" -c 'import torch; assert hasattr(torch.nn.functional,"scaled_dot_product_attention")' >/dev/null 2>&1; then
    "$app/.venv/bin/python" -m pip install 'torch>=2.5,<3' --index-url https://download.pytorch.org/whl/cpu
  fi
  rm -f "$app/.system-python"
fi
if [[ ! -e "$state/development-v49" ]]; then
  tmp=$(mktemp -d "$state/.development-v49-XXXXXX")
  cp "$src/seed/"{best.pt,latest.pt,metrics.jsonl} "$tmp/"
  mv -T "$tmp" "$state/development-v49"
fi
# Install the specialist in its own resumable training directory.
if [[ ! -e "$state/composition-v49" ]]; then
  tmp=$(mktemp -d "$state/.composition-v49-XXXXXX")
  for f in best.pt latest.pt metrics.jsonl; do
    install -m 600 "$src/seed/composition-$f" "$tmp/$f"
  done
  mv -T "$tmp" "$state/composition-v49"
fi
if [[ ! -f "$state/composition-v49/best.pt" || ! -f "$state/composition-v49/latest.pt" ]]; then
  echo 'Existing specialist directory incomplete; preserved.' >&2; exit 1
fi
if [[ ! -f "$state/development-v49/best.pt" || ! -f "$state/development-v49/latest.pt" ]]; then
  echo 'Existing v0.49 development directory incomplete; preserved.' >&2; exit 1
fi
cat > "$HOME/.local/bin/seth-native49" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
app="$HOME/.local/share/seth-native-v49/app"
export SETH_NATIVE_HOME="${SETH_NATIVE_HOME:-$HOME/.local/share/seth-native}"
py="$app/.venv/bin/python"
if [[ -f "$app/.system-python" ]]; then IFS= read -r py < "$app/.system-python"; fi
case "${1:-}" in
 adaptive) shift; exec "$py" "$app/adaptive.py" "$@" ;;
 composition-train) shift; exec "$py" "$app/intelligence.py" train --output "$SETH_NATIVE_HOME/composition-v49" --model "$SETH_NATIVE_HOME/development-v49/best.pt" "$@" ;;
 atlas|atlas-*) exec "$py" "$app/atlas.py" "$@" ;;
 self-handoff) exec "$py" "$app/self_handoff.py" "$@" ;;
 self-feedback-ticket|self-feedback-check|self-feedback-archive) exec "$py" "$app/self_feedback.py" "$@" ;;
 self-verify) exec "$py" "$app/self_verify.py" "$@" ;;
 self-plan|self-plan-check|self-plan-review) exec "$py" "$app/self_plan.py" "$@" ;;
 self-audit-full|self-dossier|self-delta) exec "$py" "$app/self_dossier.py" "$@" ;;
 self-audit|self-history|self-compare|self-review|self-reviews) exec "$py" "$app/self_review.py" "$@" ;;
 complete-batch) shift; exec "$py" "$app/batch_decode.py" "$@" ;;
 hardware|runtime-*) exec "$py" "$app/runtime_profile.py" "$@" ;;
 train) shift; exec "$py" "$app/balanced.py" "$@" ;;
 complete-topic) shift; exec "$py" "$app/topic_ground.py" "$@" ;;
 arithmetic-lesson) exec "$py" "$app/arithmetic_lessons.py" "$@" ;;
 arithmetic-learn|arithmetic-proposal-check) exec "$py" "$app/lesson_memory.py" "$@" ;;
 code-reading) shift; exec "$py" "$app/code_reading.py" "$@" ;;
 reading-trace) shift; exec "$py" "$app/reading_trace.py" "$@" ;;
 function-flow) shift; exec "$py" "$app/function_flow.py" "$@" ;;
 flow-brief) shift; exec "$py" "$app/flow_brief.py" "$@" ;;
 first-session) shift; exec "$py" "$app/first_session.py" "$@" ;;
 second-session) shift; exec "$py" "$app/second_session.py" "$@" ;;
 project-structure) shift; exec "$py" "$app/project_structure.py" "$@" ;;
 report-bridge) shift; exec "$py" "$app/report_bridge.py" "$@" ;;
 build-report) shift; exec "$py" "$app/build_report.py" "$@" ;;
 dashboard) shift; exec "$py" "$app/collaboration_dashboard.py" "$@" ;;
 crash-frames) shift; exec "$py" "$app/crash_frames.py" "$@" ;;
 project-logs) shift; exec "$py" "$app/project_logs.py" "$@" ;;
 calculation-audit) exec "$py" "$app/calculation_audit.py" "$@" ;;
 calculation-practice) exec "$py" "$app/calculation_practice.py" "$@" ;;
 calculation-exercise) exec "$py" "$app/calculation_exercise.py" "$@" ;;
 calculation-propose) exec "$py" "$app/calculation_construct.py" "$@" ;;
 calculation-review) exec "$py" "$app/calculation_review.py" "$@" ;;
 repair-review|work-repair-review) exec "$py" "$app/repair_review.py" "$@" ;;
 repair-propose|work-repair) exec "$py" "$app/repair.py" "$@" ;;
 synthesize|work-synthesize) exec "$py" "$app/synthesis.py" "$@" ;;
 behavior-*) exec "$py" "$app/behavior.py" "$@" ;;
 work-*) exec "$py" "$app/development.py" "$@" ;;
 workflow-*) exec "$py" "$app/workflow.py" "$@" ;;
 topic-*|wiki) exec "$py" "$app/topics.py" "$@" ;;
 index|search|revision) exec "$py" "$app/waypoints.py" "$@" ;;
 ground|complete-project) exec "$py" "$app/grounded.py" "$@" ;;
 task-new|task-save|task-show|task-list) exec "$py" "$app/task_memory.py" "$@" ;;
 strength-benchmark) shift; exec "$py" "$app/strength_benchmark.py" "$SETH_NATIVE_HOME/development-v49/best.pt" "$@" ;;
 benchmark) shift; exec "$py" "$app/benchmark.py" "$SETH_NATIVE_HOME/development-v49/best.pt" "$@" ;;
 *) exec "$py" "$app/native.py" "$@" ;;
esac
EOF
chmod +x "$HOME/.local/bin/seth-native49"
printf 'Installed: %s\n' "$HOME/.local/bin/seth-native49"
"$HOME/.local/bin/seth-native49" info
