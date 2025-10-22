#!/usr/bin/env python3
"""
Script to resume simulation:
- spawns vehicle from log at specified time and logs trajectory
"""

import re
import argparse
import carla
import csv
import os
import random
import numpy as np
import time
from datetime import datetime

def parse_frame_at_time(log_info, target_time):
    """Parse log and extract vehicle state closest to target_time"""
    
    # Extract map name
    map_match = re.search(r'Map: (\w+)', log_info)
    map_name = map_match.group(1) if map_match else 'Town03'
    
    # Find all frames
    frame_pattern = r'Frame \d+ at ([\d.]+) seconds\n(.+?)(?=Frame \d+|$)'
    frames = re.findall(frame_pattern, log_info, re.DOTALL)

    # print("first 15 frames from frame_pattern", frames[:15])
    
    if not frames:
        raise ValueError("No frames found")
    
    # Find closest frame
    closest = min(frames, key=lambda f: abs(float(f[0]) - target_time))
    # print("Closest Frame", closest)
    timestamp = float(closest[0])
    frame_data = closest[1]
    
    print(f"Found frame at {timestamp}s (requested {target_time}s)")
    
    # Parse vehicle position
    pos_pattern = r'Id: (\d+) Location: \(([-\d.e+]+), ([-\d.e+]+), ([-\d.e+]+)\) Rotation \(([-\d.e+]+), ([-\d.e+]+), ([-\d.e+]+)\)'
    positions = re.findall(pos_pattern, frame_data)
    
    # Parse velocity
    vel_pattern = r'Id: (\d+) linear_velocity: \(([-\d.e+]+), ([-\d.e+]+), ([-\d.e+]+)\)'
    velocities = {m[0]: (float(m[1]), float(m[2]), float(m[3])) for m in re.findall(vel_pattern, frame_data)}
    
    # Parse controls
    ctrl_pattern = r'Id: (\d+) Steering: ([-\d.]+) Throttle: ([-\d.]+) Brake ([-\d.]+)'
    controls = {m[0]: (float(m[1]), float(m[2]), float(m[3])) for m in re.findall(ctrl_pattern, frame_data)}
    
    # Find vehicle type from log
    create_pattern = r'Create (\d+): (vehicle\.[\w.]+) \(1\)'
    vehicle_types = {m[0]: m[1] for m in re.finditer(create_pattern, log_info)}
    
    # Get first non-spectator vehicle (prefer ID 109)
    vehicle_data = None
    for vid, x, y, z, pitch, yaw, roll in positions:
        if vid == '24':  # skip spectator
            continue
        vehicle_data = {
            'id': vid,
            'type': vehicle_types.get(vid, 'vehicle.tesla.model3'),
            'pos': (float(x), float(y), float(z)),
            'rot': (float(pitch), float(yaw), float(roll)),
            'vel': velocities.get(vid),
            'ctrl': controls.get(vid)
        }
        if vid == '109':  # prefer this one
            break
    
    if not vehicle_data:
        raise ValueError("No vehicle found")
    
    print(f"Vehicle {vehicle_data['id']}: {vehicle_data['type']}")
    print(f"  Position: {vehicle_data['pos']}")
    
    return {'map': map_name, 'time': timestamp, 'vehicle': vehicle_data}

def spawn_vehicle(world, vdata):
    """Spawn vehicle with state from log"""
    
    bp = world.get_blueprint_library().find(vdata['type'])
    transform = carla.Transform(
        carla.Location(*vdata['pos']),
        carla.Rotation(*vdata['rot'])
    )
    
    vehicle = world.try_spawn_actor(bp, transform)
    if not vehicle:
        print("Spawn failed, trying with Z offset...")
        transform.location.z += 0.5
        vehicle = world.try_spawn_actor(bp, transform)
    
    if not vehicle:
        raise RuntimeError("Failed to spawn vehicle")
    
    print(f"Spawned vehicle (ID: {vehicle.id})")
    
    world.tick()
    
    # Apply velocity if available
    if vdata['vel']:
        vehicle.set_target_velocity(carla.Vector3D(*vdata['vel']))
    
    # Apply control if available  
    if vdata['ctrl']:
        steer, throttle, brake = vdata['ctrl']
        vehicle.apply_control(carla.VehicleControl(
            throttle=throttle,
            steer=steer,
            brake=brake
        ))
    
    return vehicle

def log_trajectory(vehicle, world, duration, output, record_video=False):
    """Run simulation and log trajectory"""
    
    print(f"Running for {duration}s...")
    
    # Sync mode should already be enabled, but verify settings
    settings = world.get_settings()
    if not settings.synchronous_mode:
        print("Warning: Enabling synchronous mode (should already be set)")
        settings.synchronous_mode = True
        settings.fixed_delta_seconds = 0.05
        world.apply_settings(settings)
    
    # Optional: Add camera for video recording
    camera = None
    if record_video:
        video_dir = output.replace('.csv', '_frames')
        os.makedirs(video_dir, exist_ok=True)
        
        print(f"Attaching camera, saving to {video_dir}/")
        bp_lib = world.get_blueprint_library()
        camera_bp = bp_lib.find('sensor.camera.rgb')
        camera_bp.set_attribute('image_size_x', '1920')
        camera_bp.set_attribute('image_size_y', '1080')
        camera_bp.set_attribute('fov', '110')
        
        # Mount camera behind vehicle
        camera_transform = carla.Transform(
            carla.Location(x=-5.0, z=2.5),  # 5m behind, 2.5m up
            carla.Rotation(pitch=-10)  # slight downward angle
        )
        camera = world.spawn_actor(camera_bp, camera_transform, attach_to=vehicle)
        camera.listen(lambda image: image.save_to_disk(f'{video_dir}/frame_{image.frame:06d}.jpg'))
    
    trajectory = []
    steps = int(duration / 0.05)

    print("num steps", steps)
    
    for i in range(steps):
        world.tick()
        t = vehicle.get_transform()
        v = vehicle.get_velocity()
        trajectory.append({
            'time': i * 0.05,
            'x': t.location.x,
            'y': t.location.y,
            'z': t.location.z,
            'vx': v.x,
            'vy': v.y,
            'vz': v.z
        })
        # print("trajectory at timestep", trajectory[-1])
        if i % 20 == 0:
            print(f"  {i}/{steps}", end='\r')
    
    print(f"\nDone! Saving to {output}")
    
    # Cleanup camera
    if camera:
        camera.stop()
        camera.destroy()
        print(f"Camera frames saved to {video_dir}/")
    
    with open(output, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['time', 'x', 'y', 'z', 'vx', 'vy', 'vz'])
        writer.writeheader()
        writer.writerows(trajectory)
    
    print(f"Saved {len(trajectory)} points")

def main():
    parser = argparse.ArgumentParser(description='Resume CARLA simulation from log')
    parser.add_argument('--log', required=True, help='Path to .log file')
    parser.add_argument('--time', type=float, required=True, help='Time to resume from (seconds)')
    parser.add_argument('--duration', type=float, default=5.0, help='Duration to run (seconds)')
    parser.add_argument('--output', default='trajectory.csv', help='Output CSV file')
    parser.add_argument('--video', action='store_true', help='Record video from camera')
    parser.add_argument('--seed', type=int, default=42, help='Random seed for deterministic simulation (default: 42)')
    
    args = parser.parse_args()
    
    # Convert to absolute path
    log_path = os.path.abspath(args.log)
    print(f"Log file: {log_path}")
    
    if not os.path.exists(log_path):
        print(f"ERROR: Log file not found: {log_path}")
        return
    
    print("Connecting to CARLA...")
    client = carla.Client('localhost', 2000)
    client.set_timeout(20.0)
    
    print(f"Reading log from CARLA...")
    log_info = client.show_recorder_file_info(log_path, True)
    
    if not log_info or len(log_info) < 100:
        print(f"ERROR: No log data returned from CARLA")
        print(f"Response: {log_info[:200] if log_info else 'None'}")
        return
    
    print(f"Got {len(log_info)} characters of log data")

    # DEBUG: Print first 300 lines of log_info
    print("=" * 80)
    print("FIRST 300 LINES OF LOG_INFO FROM CARLA API:")
    print("=" * 80)
    lines = log_info.split('\n')
    for i, line in enumerate(lines[:300]):
        print(f"{i+1:3d}: {line}")
    print("=" * 80)
    print(f"Total lines in log_info: {len(lines)}")
    print("=" * 80)
    
    print("Parsing frame...")
    data = parse_frame_at_time(log_info, args.time)
    
    print(f"Loading map: {data['map']}")
    world = client.load_world(data['map'])

    print("Map data", data['map'])
    print("full data", data)


    print(f"Sleeping now: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    # Sleep for a bit
    time.sleep(10.0)
    print(f"Resuming now: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Set up synchronous mode and deterministic settings BEFORE spawning
    print("Configuring world for deterministic simulation...")
    settings = world.get_settings()
    settings.synchronous_mode = True
    settings.fixed_delta_seconds = 0.05  # 20 FPS
    
    # For maximum determinism, disable substeps (forces single physics step per frame)
    # This reduces floating point accumulation errors
    settings.substepping = True
    settings.max_substep_delta_time = 0.01  # Smaller substeps = more stable
    settings.max_substeps = 10
    
    # Apply world settings first
    world.apply_settings(settings)
    
    # Set deterministic seed if provided
    if args.seed is not None:
        print(f"Setting random seed: {args.seed}")
        random.seed(args.seed)
        np.random.seed(args.seed)
        
        # Set Traffic Manager seed (for any AI vehicles)
        traffic_manager = client.get_trafficmanager(8000)
        traffic_manager.set_random_device_seed(args.seed)
        traffic_manager.set_synchronous_mode(True)
    
    world.tick()  # Important: tick once after settings change
    print("✓ Synchronous mode enabled with deterministic settings")
    
    print("Spawning vehicle...")
    vehicle = spawn_vehicle(world, data['vehicle'])
    
    log_trajectory(vehicle, world, args.duration, args.output, record_video=args.video)
    
    print("Cleaning up...")
    vehicle.destroy()
    print("Done!")

if __name__ == '__main__':
    main()

