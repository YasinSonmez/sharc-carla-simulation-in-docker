#!/bin/bash
# Automated test script for quick_resume.py
# Starts CARLA, runs resume script, cleans up

set -e

LOG_FILE=${1:-data/recordings/test.log}
RESUME_TIME=${2:-15.0}
OUTPUT_CSV=${3:-trajectory.csv}
SEED=${4:-42}

echo "=========================================="
echo "CARLA Resume Test"
echo "=========================================="
echo "Log file: $LOG_FILE"
echo "Resume time: ${RESUME_TIME}s"
echo "Output: $OUTPUT_CSV"
echo "Random seed: $SEED"
echo "=========================================="
echo

# Check if log file exists
if [ ! -f "$LOG_FILE" ]; then
    echo "Error: Log file not found: $LOG_FILE"
    exit 1
fi

# Start CARLA in background
echo "Starting CARLA server..."
apptainer exec --nv -e carla-simulation.sif \
    /home/carla/CarlaUE4.sh -RenderOffScreen -nosound -carla-port=2000 &
CARLA_PID=$!

echo "CARLA PID: $CARLA_PID"

# Cleanup function
cleanup() {
    echo
    echo "Cleaning up CARLA server..."
    if kill -0 $CARLA_PID 2>/dev/null; then
        kill -TERM $CARLA_PID 2>/dev/null || true
        sleep 2
        if kill -0 $CARLA_PID 2>/dev/null; then
            kill -KILL $CARLA_PID 2>/dev/null || true
        fi
    fi
    echo "Cleanup complete"
}

trap cleanup EXIT

# Wait for CARLA to be ready
echo "Waiting for CARLA to start (15 seconds)..."
sleep 15

# Run resume script
echo
echo "Running resume script..."
echo "=========================================="
apptainer exec --nv -e carla-simulation.sif \
    python3 quick_resume.py \
    --log "$LOG_FILE" \
    --time "$RESUME_TIME" \
    --duration 5.0 \
    --output "$OUTPUT_CSV" \
    --seed "$SEED" \
    --video

EXIT_CODE=$?

echo "=========================================="

if [ $EXIT_CODE -eq 0 ]; then
    echo
    echo "✓ Test completed successfully!"
    if [ -f "$OUTPUT_CSV" ]; then
        LINE_COUNT=$(wc -l < "$OUTPUT_CSV")
        echo "  Trajectory file: $OUTPUT_CSV ($LINE_COUNT lines)"
        echo
        echo "First few lines:"
        head -5 "$OUTPUT_CSV"
    fi
else
    echo
    echo "✗ Test failed with exit code: $EXIT_CODE"
fi

exit $EXIT_CODE

