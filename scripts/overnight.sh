#!/bin/bash
# Overnight batch: every realistic experiment on 20 mines (step 7: 7 days, ~600 runs, ~3-4 h on 10 cores;
# what's left of the step 7 fleet sweep: 75 runs, ~30 min; step 8: 14 days, 220 runs, ~3 h;
# step 9, the re-baseline in the honest world: seed-42 GIF ~5 min, then 14 days x 360 runs, ~6 h).
# Steps 5-8 pin the kind world they were published in (sim.config.KIND_WORLD), so re-runs reproduce them.
#
#   scripts/overnight.sh            run it plugged in, lid open; it keeps the Mac awake while it runs
#   tail -f runs/overnight.log      watch progress (optional)
#
# Safe to re-run: finished parts are skipped, and inside step7.py finished runs are skipped too.
cd "$(dirname "$0")/.." || exit 1
mkdir -p runs/done
LOG=runs/overnight.log
caffeinate -is -w $$ &              # no sleep while this script runs
SEEDS="42 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19"
failed=""

step() {
    name=$1; shift
    if [ -f "runs/done/$name" ]; then echo "skip $name (done)" | tee -a "$LOG"; return; fi
    echo "=== $name  start $(date '+%H:%M')" | tee -a "$LOG"
    if "$@" >> "$LOG" 2>&1; then
        touch "runs/done/$name"; echo "=== $name  done  $(date '+%H:%M')" | tee -a "$LOG"
    else
        failed="$failed $name"; echo "=== $name  FAILED $(date '+%H:%M') (see $LOG)" | tee -a "$LOG"
    fi
}

echo "##### overnight batch, started $(date)" | tee -a "$LOG"
step step7          venv/bin/python scripts/step7.py
step sensing        venv/bin/python scripts/sensing.py --seeds $SEEDS
step ground_control venv/bin/python scripts/ground_control.py --seeds $SEEDS
step radio          venv/bin/python scripts/radio.py
step step7_fleet    venv/bin/python scripts/step7.py --setups haulers_2 haulers_3 haulers_5 haulers_6 haulers_8 \
                        diggers_1 diggers_3 scouts_1 scouts_3 bays_2 haulers_6_bays_2 no_feedback battery battery_2030 ideal_comms \
                        no_pheromones old_smell   # these two re-run only to add the days-to-80% progress series
step step8          venv/bin/python scripts/step8.py
step step9_gif      venv/bin/python scripts/run_sim.py --seed 42 --out runs/realistic   # for review before media/
step step9          venv/bin/python scripts/step9.py
step step9_report   venv/bin/python scripts/step9.py --report
if [ -n "$failed" ]; then
    echo "##### finished $(date) with failures:$failed" | tee -a "$LOG"; exit 1
fi
echo "##### all done $(date)" | tee -a "$LOG"
