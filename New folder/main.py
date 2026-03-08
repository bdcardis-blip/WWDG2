# ---------------------------------------------------------
# PROJECT Wunderwaffe DG2
# OWNER: BRAEDEN CARDIS
# ---------------------------------------------------------

import time
import board
import neopixel
import audioio
import digitalio
import random
import math
from digitalio import DigitalInOut, Direction, Pull
from analogio import AnalogIn

# --- SETUP ---
bar_pixels = 17
barrel = neopixel.NeoPixel(board.D5, bar_pixels, brightness=0.25, auto_write=False)
VT1 = neopixel.NeoPixel(board.D9, 1, brightness=0.72, auto_write=False)
VT2 = neopixel.NeoPixel(board.D10, 1, brightness=0.72, auto_write=False)
VT3 = neopixel.NeoPixel(board.D11, 1, brightness=0.72, auto_write=False)

audio = audioio.AudioOut(board.A0)

def play_sound(file_name):
    try:
        if audio.playing:
            audio.stop()
        f = open(file_name + ".wav", "rb")
        wave_file = audioio.WaveFile(f)
        audio.play(wave_file)
    except Exception:
        pass 

def clamp(val):
    return max(0, min(255, int(val)))

trigger = DigitalInOut(board.D13); trigger.direction = Direction.INPUT; trigger.pull = Pull.UP
sensor = DigitalInOut(board.D12); sensor.direction = Direction.INPUT; sensor.pull = Pull.UP 
switch = DigitalInOut(board.D6); switch.direction = Direction.INPUT; switch.pull = Pull.UP
pot = AnalogIn(board.A2)

# COLORS
YELLOW, RED, PURPLE = (255, 100, 0), (255, 0, 0), (180, 0, 255)
DEEP_BLUE, NEON_TEAL, BLACK = (0, 0, 200), (0, 255, 180), (0, 0, 0)

# --- State ---
mode, on_state, trigger_count = 1, False, 0
pulse_pos, idle_pulse_pos, idle_next_start = -1, -1, 0 
last_step_time, last_idle_time, fade_start_time = 0, 0, 0
trigger_ready = True 
eject_ready = False 
offsets = [random.uniform(0, 100) for _ in range(5)]

elec_color = DEEP_BLUE
last_flicker_time = 0
flicker_interval = 0.05 

while True:
    now = time.monotonic()
    
    # 1. POT CHECK
    val = pot.value
    old_mode = mode
    if val < 7000: mode = 1
    elif 32000 < val < 43000: mode = 2
    elif val > 60000: mode = 3

    if mode != old_mode:
        fade_start_time = now 
        if on_state: play_sound("PAP_Ding") 
    
    # 2. POWER SWITCH (RS)
    is_switched_on = not switch.value
    if is_switched_on and not on_state:
        on_state = True
        eject_ready = True 
        fade_start_time = now
        play_sound("RS_On")
    elif not is_switched_on and on_state:
        if (now - fade_start_time) > 0.4:
            on_state = False
            play_sound("RS_Off")
            
    # 3. FADE & COLORS
    fade_progress = min(1.0, (now - fade_start_time) / 0.4) if is_switched_on else max(0.0, 1.0 - (now - fade_start_time) / 0.4)
    pwr_c = YELLOW if mode == 1 else (RED if mode == 2 else PURPLE)
    cur_c = YELLOW if mode == 1 else (RED if mode == 2 else PURPLE)

    # 4. EJECT LOGIC (Reset trigger_count to 0 restores all tubes)
    if not sensor.value: # Magnet detected (Sensor goes LOW)
        if eject_ready and pulse_pos == -1 and not audio.playing:
            play_sound("Eject")
            trigger_count = 0 
            eject_ready = False 
    
    # 5. TRIGGER LOGIC
    max_shots = 6 if mode > 1 else 3
    if on_state and is_switched_on:
        if not trigger.value:
            if trigger_ready and trigger_count < max_shots and pulse_pos == -1:
                time.sleep(0.005) # Battery stability delay
                trigger_count += 1
                pulse_pos = 0
                last_step_time = now
                trigger_ready = False 
                play_sound("Fire" if trigger_count < max_shots else "Fire_Last")
        else:
            trigger_ready = True 
    
    # 6. RENDERING
    for i in range(1, bar_pixels): barrel[i] = BLACK 
    
    if now - last_flicker_time > flicker_interval:
        elec_color = NEON_TEAL if random.random() > 0.7 else DEEP_BLUE
        flicker_interval = random.uniform(0.02, 0.15)
        last_flicker_time = now

    # Idle Arcs (Only if RS is ON)
    if is_switched_on and not audio.playing and pulse_pos == -1:
        if idle_pulse_pos == -1 and now > idle_next_start:
            idle_pulse_pos = 0; last_idle_time = now
        if idle_pulse_pos >= 0:
            if now - last_idle_time > 0.06: idle_pulse_pos += 1; last_idle_time = now
            if idle_pulse_pos >= bar_pixels + 3:
                idle_pulse_pos = -1; idle_next_start = now + random.uniform(5.0, 15.0)
            else:
                for i in range(3):
                    idx = idle_pulse_pos - i
                    if 1 <= idx < bar_pixels: 
                        barrel[idx] = (clamp(elec_color[0]*0.5), clamp(elec_color[1]*0.5), clamp(elec_color[2]*0.5))

    # Firing Bolt
    if pulse_pos >= 0:
        if now - last_step_time > 0.01: pulse_pos += 1; last_step_time = now
        if pulse_pos >= bar_pixels + 3: pulse_pos = -1
        else:
            for i in range(3):
                idx = pulse_pos - i
                if 1 <= idx < bar_pixels: barrel[idx] = elec_color

    # 7. TUBE MASKING
    m1 = m2 = m3 = 1.0
    if mode == 1:
        if trigger_count >= 1: m1 = 0.0
        if trigger_count >= 2: m2 = 0.0
        if trigger_count >= 3: m3 = 0.0
    else:
        if trigger_count >= 2: m1 = 0.0
        if trigger_count >= 4: m2 = 0.0
        if trigger_count >= 6: m3 = 0.0

    # 8. OUTPUT
    # BARREL 0: Always On / Pilot Light
    f_b0 = (0.7 + (math.sin(now * 20 + offsets[0]))*0.2)
    barrel[0] = (clamp(pwr_c[0]*f_b0), clamp(pwr_c[1]*f_b0), clamp(pwr_c[2]*f_b0))

    # TUBES (Respect RS Power and Ejection)
    flare_val = 1.5 if (0 <= pulse_pos <= 5) else 1.0
    for vt, m, off, speed in [(VT1, m1, 1, 14), (VT2, m2, 2, 22), (VT3, m3, 3, 19)]:
        if not is_switched_on and trigger_count == 0:
            vt[0] = BLACK # Off when RS is off and gun is "clean"
        else:
            flicker = 0.65 + (math.sin(now * speed + offsets[off]))*0.25
            brightness = fade_progress if is_switched_on else 1.0
            final_m = m * flicker * flare_val * brightness
            vt[0] = (clamp(cur_c[0]*final_m), clamp(cur_c[1]*final_m), clamp(cur_c[2]*final_m))

    barrel.show(); VT1.show(); VT2.show(); VT3.show()