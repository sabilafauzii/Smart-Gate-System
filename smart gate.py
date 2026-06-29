import network
import time
import urequests
from machine import Pin, PWM, SoftSPI, time_pulse_us
from mfrc522 import MFRC522

# --- CONFIGURATION ---
WIFI_SSID = "Jiha"
WIFI_PASS = "najihahali"
MOBIUS_IP = "172.20.10.4"  

servo = PWM(Pin(13), freq=50)

trig = Pin(26, Pin.OUT)
echo = Pin(25, Pin.IN)

rfid = MFRC522(sck=18, mosi=23, miso=19, rst=4, cs=5)

# --- FUNCTIONS ---
def set_gate(angle):
    duty = int(((angle / 180) * 102) + 26)
    servo.duty(duty)

def get_distance():
    """Returns distance in CM. Returns 999 if timeout/error."""
    try:
        trig.value(0)
        time.sleep_us(2)
        trig.value(1)
        time.sleep_us(10)
        trig.value(0)
        
        pulse_time = time_pulse_us(echo, 1, 30000) 
        if pulse_time < 0: return 999
        
        dist = (pulse_time * 0.0343) / 2
        return dist
    except:
        return 999

def wait_for_vehicle_exit():
    """Keeps gate open until vehicle moves away (> 10cm)"""
    print("Gate OPEN. Waiting for vehicle to exit...")
    while True:
        dist = get_distance()
        print(f"Vehicle Distance: {dist:.1f} cm")
        
        if dist > 10:  
            print("Vehicle left (> 10cm). Closing Gate.")
            time.sleep(1) 
            break
        
        time.sleep(0.5)
    
    set_gate(0)   
    print(" >>> Gate Closed")

# --- COMMUNICATIONS ---
def send_tag_to_mobius(tag_id):
    url = f"http://{MOBIUS_IP}:7579/Mobius/smartGate/rfid"
    headers = {'X-M2M-Origin': 'S-Gate', 'X-M2M-RI': '12345', 'Content-Type': 'application/json; ty=4'}
    try:
        urequests.post(url, json={"m2m:cin": {"con": tag_id}}, headers=headers).close()
        print(f" [Sent] {tag_id} -> Mobius")
    except: pass

def check_manual_switch():
    """
    Checks if the Manual Switch on Dashboard is ON or OFF.
    Returns: True if Manual Open is active, False if Idle.
    """
    url = f"http://{MOBIUS_IP}:7579/Mobius/smartGate/gate/la"
    headers = {'X-M2M-Origin': 'S-Gate', 'X-M2M-RI': '12345', 'Accept': 'application/json'}
    try:
        res = urequests.get(url, headers=headers)
        if res.status_code == 200:
            data = res.json()
            if "m2m:cin" in data:
                command = data["m2m:cin"]["con"]
                
                if command == "OPEN":
                    print(" [Manual Mode] Switch ON -> Holding Gate Open")
                    set_gate(90) 
                    return True

                elif command == "IDLE":
                    return False
        res.close()
    except: pass
    return False

# --- WIFI CONNECT ---
print("Connecting to WiFi...", end="")
wlan = network.WLAN(network.STA_IF)
wlan.active(True)
wlan.connect(WIFI_SSID, WIFI_PASS)

retry = 0
while not wlan.isconnected():
    time.sleep(1)
    print(".", end="")
    retry += 1
    if retry > 20: break
print("\nWiFi Connected! IP:", wlan.ifconfig()[0])

# --- MAIN LOOP ---
set_gate(0)
print("System Ready.")

loop_counter = 0

while True:
    try:
        is_manual_active = check_manual_switch()

        if is_manual_active:
            time.sleep(0.5)
            continue
        
        current_dist = get_distance()

        if current_dist <= 5:
            print(f"Vehicle Detected ({current_dist:.1f}cm). Scanning RFID...")

            (stat, tag_type) = rfid.request(rfid.REQIDL)
            if stat == rfid.OK:
                (stat, uid) = rfid.anticoll()
                if stat == rfid.OK:
                    tag_id = "0x%02x%02x%02x%02x" % (uid[0], uid[1], uid[2], uid[3])
                    print(f"Scanned: {tag_id}")
                    send_tag_to_mobius(tag_id)
                    
                    time.sleep(1) 

                    if check_manual_switch(): 
                        print(" >>> Authorized! Auto-Opening Gate.")
                        wait_for_vehicle_exit()
                    
                    time.sleep(2) 
        else:
            set_gate(0)
            
            if loop_counter % 20 == 0:
                print(f"Waiting for vehicle... (Current: {current_dist:.1f}cm)")
        
        loop_counter += 1
        time.sleep(0.1)

    except Exception as e:
        print(f"Error: {e}")
        rfid.init()
