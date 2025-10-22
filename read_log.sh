#!/bin/bash
# Simple script to dump CARLA log contents to a text file

LOG_FILE="${1:-data/recordings/test.log}"
OUTPUT_FILE="${2:-log_contents.txt}"

# Get absolute paths
ABS_LOG_FILE="$(readlink -f $LOG_FILE)"
ABS_OUTPUT_FILE="$(readlink -f $OUTPUT_FILE 2>/dev/null || echo "$(pwd)/$OUTPUT_FILE")"

echo "Reading log: $ABS_LOG_FILE"
echo "Output: $ABS_OUTPUT_FILE"

# Start CARLA
echo "Starting CARLA server..."
apptainer exec --nv -e carla-simulation.sif /home/carla/CarlaUE4.sh -RenderOffScreen -nosound -carla-port=2000 &
CARLA_PID=$!

# Wait for it
echo "Waiting for server..."
sleep 15

# Dump the log
echo "Extracting log data..."
apptainer exec --nv -e carla-simulation.sif python3 -c "
import carla
client = carla.Client('localhost', 2000)
client.set_timeout(10.0)
info = client.show_recorder_file_info('$ABS_LOG_FILE', True)
with open('$ABS_OUTPUT_FILE', 'w') as f:
    f.write(info)
print('Saved to $ABS_OUTPUT_FILE')
"

# Kill CARLA
echo "Stopping server..."
kill $CARLA_PID 2>/dev/null
sleep 2
pkill -f CarlaUE4 2>/dev/null

echo "Done! View with: less $OUTPUT_FILE"

