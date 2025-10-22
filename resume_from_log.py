#!/usr/bin/env python3
"""
resume_from_log_full.py

Resume CARLA simulation from a recorder log with additional data enabled.

Steps:
  1) Replay log up to RESUME_TIME
  2) Capture vehicle state (transform, velocity, control, physics)
  3) Spawn a new live simulation using that snapshot
  4) Continue simulating for CONTINUE_DURATION seconds
"""

import os
import time
import logging
import argparse
import carla

# ---- User parameters ----
LOG_FILE = "~/tutorial/recorder/recording03.log"  # path to log file
RESUME_TIME = 15.0   # seconds to replay before snapshot
CONTINUE_DURATION = 10.0  # seconds to continue simulation
TICK_DT = 0.05       # fixed delta seconds

# ---- Helpers ----
def expand_path(p):
    return os.path.expanduser(p)

def capture_vehicle_snapshot(world):
    """Capture all vehicles' state including velocity, control, and physics."""
    snapshot = []
    for vehicle in world.get_actors().filter("vehicle.*"):
        control = None
        try:
            control = vehicle.get_control()
        except:
            pass
        physics = None
        try:
            physics = vehicle.get_physics_control()
        except:
            pass
        snapshot.append({
            "type_id": vehicle.type_id,
            "transform": vehicle.get_transform(),
            "velocity": vehicle.get_velocity(),
            "angular_velocity": vehicle.get_angular_velocity(),
            "control": control,
            "physics": physics
        })
    weather = world.get_weather()
    map_name = world.get_map().name
    return {"map_name": map_name, "weather": weather, "vehicles": snapshot}

def recreate_world_from_snapshot(client, snapshot):
    """Load a fresh world and spawn actors using captured snapshot."""
    new_world = client.load_world(snapshot["map_name"])
    new_world.set_weather(snapshot["weather"])
    bp_lib = new_world.get_blueprint_library()
    spawned = []

    for rec in snapshot["vehicles"]:
        bp = bp_lib.find(rec["type_id"])
        if bp is None:
            logging.warning(f"No blueprint for {rec['type_id']}, skipping")
            continue

        # try normal spawn
        actor = new_world.try_spawn_actor(bp, rec["transform"])
        if actor is None:
            # offset slightly if collision prevents spawn
            t2 = rec["transform"]
            t2.location.z += 0.2
            actor = new_world.try_spawn_actor(bp, t2)
        if actor is None:
            # final attempt
            actor = new_world.spawn_actor(bp, rec["transform"])

        if actor:
            try:
                actor.set_velocity(rec["velocity"])
                actor.set_angular_velocity(rec["angular_velocity"])
            except:
                pass
            if rec["control"] is not None:
                try:
                    actor.apply_control(rec["control"])
                except:
                    pass
            if rec["physics"] is not None:
                try:
                    actor.apply_physics_control(rec["physics"])
                except:
                    try:
                        actor.set_physics_control(rec["physics"])
                    except:
                        pass
            spawned.append(actor)
    logging.info(f"Spawned {len(spawned)} vehicles in new world.")
    return new_world, spawned

# ---- Main ----
def main(log_file, resume_time, continue_duration):
    client = carla.Client("127.0.0.1", 2000)
    client.set_timeout(20.0)

    log_file = expand_path(log_file)
    world = client.get_world()
    original_settings = world.get_settings()

    try:
        print(f"Replaying '{log_file}' up to {resume_time}s...")
        client.replay_file(log_file, 0.0, resume_time, 0)

        # wait a bit for replay to run
        time.sleep(resume_time + 1.0)

        print("Capturing snapshot from replay...")
        snap = capture_vehicle_snapshot(client.get_world())
        print(f"Captured {len(snap['vehicles'])} vehicles.")

        print("Recreating live simulation from snapshot...")
        new_world, spawned = recreate_world_from_snapshot(client, snap)

        # run live sim synchronously
        settings = new_world.get_settings()
        settings.synchronous_mode = True
        settings.fixed_delta_seconds = TICK_DT
        new_world.apply_settings(settings)

        steps = int(max(1, round(continue_duration / TICK_DT)))
        print(f"Continuing simulation for {continue_duration}s ({steps} steps)...")
        for _ in range(steps):
            new_world.tick()

        print("Finished resumed simulation.")

    finally:
        # clean up
        if 'spawned' in locals():
            for a in spawned:
                try:
                    a.destroy()
                except:
                    pass
        try:
            world.apply_settings(original_settings)
        except:
            pass

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description="Resume CARLA sim from recorder log with additional_data.")
    parser.add_argument("--log", default=LOG_FILE, help="Path to CARLA recorder .log file")
    parser.add_argument("--resume_time", type=float, default=RESUME_TIME, help="Seconds into log to snapshot")
    parser.add_argument("--duration", type=float, default=CONTINUE_DURATION, help="Seconds to run after recreating")
    args = parser.parse_args()
    main(args.log, args.resume_time, args.duration)
