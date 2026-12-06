# PING Raspberry Pi camera setup

Restore the rover's Raspberry Pi 4 and HQ camera (IMX477) after formatting the SD card. The **Windows laptop hosts the 2.4 GHz hotspot**. The **Pi joins it and serves H.264 video on TCP port 8888**. Run the numbered blocks on the Pi unless marked **Windows PowerShell**.

| Profile | Frame size | Rate | H.264 bitrate | Keyframe interval |
| --- | --- | --- | --- | --- |
| PINGUIN 4:3 HD, used in the install block below | 1440 × 1080 | 20 fps | 4,000,000 bit/s | 20 frames (1 s) |
| Earlier README profile | 1280 × 720 | 30 fps | 3,000,000 bit/s | 15 frames (0.5 s) |

The 4:3 row is the setting from the November 12 setup instructions. A successful run with that exact profile on the old card was never confirmed. On November 27 the reformatted Pi reported `192.168.137.212/24` on the laptop hotspot. DHCP can change that address.

With a terminal open as `rover@alexc`, apply the Wi-Fi settings in step 2, then install the camera stream in step 3.

## 1. Get a terminal on the fresh Pi

In Windows **Settings > Network & internet > Mobile hotspot**, select **2.4 GHz**, turn the hotspot on and disable its automatic power-off if you need it to remain available with the Pi offline.

For a headless install, use Raspberry Pi Imager to write **Raspberry Pi OS Lite (64-bit)**. Set the username to `rover`, hostname to `alexc`, Wi-Fi country to the deployment country and Wi-Fi credentials to the laptop hotspot's exact SSID and password. Enable SSH and configure a password or public key. Fit the CSI ribbon with the Pi powered off, then boot it. If the OS is already installed, keep it and use its configured hostname and username.

**Windows PowerShell**. Use the hostname configured in Imager.

```powershell
ssh rover@alexc.local
```

If the hostname does not resolve, check **Mobile hotspot > Connected devices** for the Pi's current IPv4 address. For the address observed on November 27, use the command below.

```powershell
ssh rover@192.168.137.212
```

If the Pi never appears, use a monitor and keyboard on the Pi, or SSH over Ethernet on a shared LAN. From that terminal, run the block below to join the hotspot. Skip it if already connected over hotspot SSH.

```bash
sudo systemctl enable --now ssh
sudo nmcli radio wifi on
nmcli -f SSID,CHAN,SIGNAL device wifi list ifname wlan0 --rescan yes
read -r -p 'Windows hotspot SSID: ' hotspotSsid
sudo nmcli --ask device wifi connect "$hotspotSsid" ifname wlan0
```

## 2. Make Wi-Fi reconnect without the camera

Raspberry Pi Imager already saved the laptop hotspot credentials. Use the existing profile. Run the fallback connection block in step 1 only if the Pi could not join with the Imager settings.

```bash
nmcli -f NAME,TYPE,DEVICE connection show
```

The current hotspot profile is `netplan-wlan0-hotspotrasp` on `wlan0`. After another reimage, substitute the name displayed for the hotspot if it has changed.

```bash
wifiProfile='netplan-wlan0-hotspotrasp'
sudo nmcli connection modify id "$wifiProfile" \
    connection.autoconnect yes \
    connection.autoconnect-retries 0 \
    802-11-wireless.powersave 2
sudo iw dev wlan0 set power_save off
```

NetworkManager retries the saved connection indefinitely when the hotspot is unavailable. The profile applies power saving value `2` at activation. The `iw` command turns it off immediately on the live interface. Wi-Fi can reconnect with the camera unplugged.

Verify the profile and live interface now and after the next reboot:

```bash
nmcli -f connection.autoconnect,connection.autoconnect-retries,802-11-wireless.powersave \
    connection show id netplan-wlan0-hotspotrasp
iw dev wlan0 get power_save
ip -4 -brief address show wlan0
```

Expect autoconnect `yes`, retries `0` (unlimited), power saving `disable` or `2 (disable)`, and `Power save: off`. When the Pi has rejoined, `wlan0` should have an IPv4 address. Use that address in PINGUIN if hostname lookup is unavailable. If the saved value returns to `default` after reboot, check the Netplan configuration that supplies the profile.

## 3. Install the camera stream

Paste this block into the Pi terminal. It lists the cameras, installs the 4:3 streaming service and starts it at boot and immediately. Package installation needs internet access only if the camera tools are missing. For a different Pi login, change `User=rover`.

```bash
(
set -e
if ! command -v rpicam-vid >/dev/null; then
    sudo apt-get update
    sudo apt-get install -y rpicam-apps
fi
rpicam-hello --list-cameras

sudo tee /etc/systemd/system/ping-camera.service >/dev/null <<'UNIT'
[Unit]
Description=PING rover HQ camera TCP stream
After=network.target
StartLimitIntervalSec=0

[Service]
Type=simple
User=rover
SupplementaryGroups=video
ExecStart=/usr/bin/rpicam-vid -t 0 -n --width 1440 --height 1080 --framerate 20 --codec h264 --bitrate 4000000 --inline --intra 20 --listen -o tcp://0.0.0.0:8888
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable ping-camera.service
sudo systemctl restart ping-camera.service
systemctl is-enabled ping-camera.service
systemctl status ping-camera.service --no-pager
ss -tan 'sport = :8888'
)
```

Look for `imx477` in the camera list. If the list is empty, power down before reseating the CSI ribbon. Before opening PINGUIN, expect `enabled`, `active (running)` and a `LISTEN` socket on port `8888`. The service keeps running when SSH closes. If the encoder exits, systemd starts it again after two seconds. For startup errors, run `sudo journalctl -b -u ping-camera.service -n 30 --no-pager`.

## 4. Connect PINGUIN and check recovery

On the laptop, close VLC or any other viewer using the Pi stream. In PINGUIN, open **Connections**, select **Pi / network camera**, enter `tcp://alexc.local:8888` (or `tcp://192.168.137.212:8888` if that is still the Pi's address) and click **Connect camera / Retry**. The listener accepts one viewer at a time.

| Event | Expected behavior |
| --- | --- |
| Encoder exits while PINGUIN is open | systemd restarts the encoder after 2 s. Once FFmpeg reports the stream ended, PINGUIN retries at 2 s intervals. The next live frame confirms recovery. |
| PINGUIN itself crashes or is closed | Relaunch PINGUIN and select the network camera again. The Pi service accepts the new connection. |
| Laptop hotspot disappears | The Pi retries its saved Wi-Fi profile. When the hotspot returns, reconnect SSH. Allow TCP time to detect the old connection. Update the GUI address if a numeric IP changed. |
| Pi reboots | NetworkManager rejoins the hotspot when available. The camera service starts at boot without an SSH login. |

To test encoder recovery with live video on screen, paste this on the Pi. It intentionally interrupts the stream once. Expect a larger restart count, an active service and moving video again in the open GUI.

```bash
systemctl show ping-camera.service -p NRestarts
sudo systemctl kill --signal=SIGKILL ping-camera.service
sleep 3
systemctl show ping-camera.service -p ActiveState -p NRestarts
```

## Diagnostics and manual restart

```bash
nmcli device status
ip -4 -brief address show wlan0
sudo journalctl -b -u NetworkManager -n 50 --no-pager
sudo journalctl -b -u ping-camera.service -n 50 --no-pager
ss -tan 'sport = :8888'
```

This restarts the encoder while keeping SSH and Wi-Fi up.

```bash
sudo systemctl restart ping-camera.service
```

## Test hotspot reconnection and Wi-Fi power saving

**Windows PowerShell**. Copy the [diagnostic script](check-pi-wifi.sh) to the Pi, then open SSH. Substitute the Pi's current IP if its hostname does not resolve.

```powershell
cd "C:\Users\alexc\Documents\GitHub\PING Project"
scp .\docu\check-pi-wifi.sh rover@alexc.local:
ssh rover@alexc.local
```

**On the Pi**, run the three commands below while connected to the hotspot. The first shows the Wi-Fi driver's current power-saving mode. The second starts a five-minute local recording. The third shows when it has begun. If `iw` is missing, install it with `sudo apt-get install iw` first.

```bash
iw dev wlan0 get power_save
sudo systemd-run --unit=ping-wifi-check --collect /bin/bash "$HOME/check-pi-wifi.sh"
sudo journalctl -fu ping-wifi-check
```

Once the first sample appears, turn the Windows hotspot off for 30 seconds, then back on. Record the time you switched it back on. The Pi keeps logging after SSH drops. Reconnect SSH and read the samples alongside NetworkManager's association and DHCP messages. If SSH stays unavailable, read the same log over Ethernet or from a keyboard and monitor before rebooting.

```bash
sudo journalctl -b -u ping-wifi-check -u NetworkManager --since "10 minutes ago" -o short-iso --no-pager
```

| Log entry | Interpretation |
| --- | --- |
| `Power save: on` or `off` | Effective Wi-Fi driver setting at sample time. The profile's `802-11-wireless.powersave` values are `0` for global default, `1` for leave as-is, `2` for disable and `3` for enable. |
| `connection.autoconnect: yes` and retries `0` | The profile permits automatic connection with unlimited activation retries. |
| Signal returns, followed by an IPv4 address and `100 (connected)` on the hotspot profile | Wi-Fi rejoined and IP configuration completed. Compare the first such timestamp with the time the hotspot returned. Check for a changed IP if SSH or PINGUIN still uses the old one. |
| `throttled=...` | Separate Pi firmware power/thermal flags. For a Pi 4, bit 0 means undervoltage now and bit 16 means undervoltage occurred since boot. A historical flag alone cannot date an event to this test. |

On December 4, the profile initially reported `default` and the driver reported `Power save: on`. After applying step 2, the profile reported `disable` and the driver reported `Power save: off`. A post-reboot check and a full hotspot dropout test were still pending.

## Earlier 720p profile

To use the earlier README settings, paste this on the Pi after step 3. To restore 4:3, repeat step 3.

```bash
sudo sed -i '/^ExecStart=/c\ExecStart=/usr/bin/rpicam-vid -t 0 -n --width 1280 --height 720 --framerate 30 --codec h264 --bitrate 3000000 --inline --intra 15 --listen -o tcp://0.0.0.0:8888' /etc/systemd/system/ping-camera.service
sudo systemctl daemon-reload
sudo systemctl restart ping-camera.service
```

[PING camera receiver](../src/ping_base/camera.py) · [PINGUIN connection dialog](../src/ping_base/dashboard.py) · [Raspberry Pi camera streaming](https://www.raspberrypi.com/documentation/accessories/camera-software.html#tcp) · [NetworkManager autoconnect settings](https://networkmanager.dev/docs/api/latest/settings-connection.html).
