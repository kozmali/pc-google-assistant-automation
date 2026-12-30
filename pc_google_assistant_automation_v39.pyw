import os
import sys
import time
import ctypes
import socket
import subprocess
import pyautogui
import json
import unicodedata
import traceback
try:
    import comtypes.client
except Exception:
    comtypes = None
import winsound
from datetime import datetime
from pycaw.pycaw import AudioUtilities, IAudioMeterInformation

# --- KNIŽNICE PRE IKONU ---
import pystray
from PIL import Image, ImageDraw, ImageFont

# =====================================================================
#               POUŽÍVATEĽSKÁ KONFIGURÁCIA (UPRAVTE TU)
# =====================================================================

VERZIA_SKRIPTU = "1.39"

# 1. Nastavenia domácej siete (skript je aktívny len doma, na cudzích sieťach spí)
HOME_SSIDS = ["Moja_Domaca_WiFi_2.4G", "Moja_Domaca_WiFi_5G"]
HOME_IP_PREFIX = "192.168.100."
# IP adresa zariadenia, ktoré odpovedá na ping LEN DOMA (napr. domáci router, NAS, smart reproduktor)
DOMACE_ZARIADENIE_IP = "192.168.100.1"

# 2. Časové limity (v sekundách)
LIMIT_NECINNOSTI = 900     # 900 = 15 minút nečinnosti a ticha pred spustením príkazov
OCHRANA_PO_VYPNUTI = 10.0  # 10 sekúnd ochrana po odoslaní príkazov

# 3. Príkazy pre Google Assistant Unofficial Desktop Client
# Príkazy odoslané po uplynutí limitu nečinnosti (napr. vypnutie zásuviek, svetiel, LED pásov, reproduktorov)
ZOZNAM_VYPNUTIE = [
    "turn off pc",
    "stop studio mini",
    "turn off left and right",
    "turn off up and down"
]

# Príkazy pri návrate k PC (vykonajú sa vždy pri pohnutí myšou)
ZOZNAM_ZAPNUTIE_ZAKLAD = [
    "turn on pc"
]

# Príkazy pri návrate k PC, ktoré sa pridajú iba vtedy, keď je vonku tma (napr. smart svetlá a LED pásy)
ZOZNAM_ZAPNUTIE_TMA = [
    "turn on left and right",
    "turn on down"
]

# 4. Nastavenia a časovanie pre Google Assistant Unofficial Desktop Client (v sekundách)
NAZOV_OKNA = "Google Assistant Unofficial Client"
CESTA_K_ASISTENTOVI = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Google Assistant\Google Assistant.exe")

DELAY_START_POZADIE = 8.0
DELAY_VYKRESLENIE = 5.0
DELAY_PREBUDENIE = 4.0
DELAY_MEDZI_PRIKAZMI = 2.6
DELAY_PISANIE = 0.04

# 5. Zobrazenie ladiacej konzoly (True = skrytá na pozadí, False = viditeľné okno CMD)
SKRYT_KONZOLU = True

# 6. Časy východu a západu slnka podľa mesiacov (1 až 12) - predvolené pre Bratislavu (upravte podľa vášho mesta)
SLNKO_KALENDAR = {
    1:  ((7, 22), (16,  7)), 2:  ((6, 42), (16, 55)), 3:  ((5, 45), (17, 42)),
    4:  ((5, 42), (19, 32)), 5:  ((5,  2), (20, 17)), 6:  ((4, 52), (20, 45)),
    7:  ((5, 12), (20, 35)), 8:  ((5, 52), (19, 52)), 9:  ((6, 37), (18, 52)),
    10: ((6, 55), (17, 50)), 11: ((7, 10), (16, 40)), 12: ((7, 37), (16,  2))
}
# 7. Pamäť hudby (voliteľné): pred odoslaním vypínacích príkazov sa Asistent
# opýta na aktuálne prehrávanie; ak hudba hrala, po návrate ju znova spustí.
# Hudba hrajúca priamo na PC (hudobný prehrávač / Spotify) bráni vypnutiu
# už vďaka detekcii zvuku (is_audio_playing).
PRIKAZ_OTAZKA_HUDBY = "what playing?"       # prázdne = dotaz pred vypnutím vypnutý
PRIKAZ_ZAPNUTIE_HUDBY = ""                  # napr. "play music on living room speaker"; prázdne = nepridávať
ADRESAR_SKRIPTU = os.path.dirname(os.path.abspath(__file__))
SUBOR_STAV_HUDBY = os.path.join(ADRESAR_SKRIPTU, "music_state.json")
LOG_HUDBY = os.path.join(ADRESAR_SKRIPTU, "music_query_log.txt")

NEHRA_ANSWER = [
    "i can't find anything playing right now",
    "i cant find anything playing right now",
    "i can't find anything playing",
    "i cant find anything playing",
    "nothing playing",
    "not playing anything",
    "you're not playing anything",
    "you are not playing anything"
]
IGNOROVANE_ODPOVEDE_HUDBY = [
    "what playing", "ask me anything", "no suggestions",
    "how can i help", "hey there", "hi! how can i help",
    "weather", "toss a coin", "what can you do",
    "please wait", "submit", "open settings", "browser didnt open"
]
# =====================================================================

pyautogui.FAILSAFE = True
CREATE_NO_WINDOW = 0x08000000 if SKRYT_KONZOLU else 0

if SKRYT_KONZOLU:
    def print(*args, **kwargs):
        pass

class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

# Nastavenie neznamienkového 32-bitového typu pre GetTickCount (prevencia pretečenia)
ctypes.windll.kernel32.GetTickCount.restype = ctypes.c_uint

def riadenie_konzoly():
    if not SKRYT_KONZOLU:
        ctypes.windll.kernel32.AllocConsole()
        sys.stdout = open('CONOUT$', 'w', encoding='utf-8')
        sys.stderr = open('CONOUT$', 'w', encoding='utf-8')

# --- DETEKCIA SPÁNKU A PREBUDENIA NOTEBOOKU ---
prebieha_prebudenie_zo_spanku = False
cas_resetu_necinnosti = time.time()
zariadenia_vypnute = False
varovanie_pipnute = False

CMPOWERNOTIFY_CALLBACK = ctypes.WINFUNCTYPE(
    ctypes.c_ulong,
    ctypes.c_void_p,
    ctypes.c_ulong,
    ctypes.c_void_p
)

class DEVICE_NOTIFY_SUBSCRIBE_PARAMETERS(ctypes.Structure):
    _fields_ = [
        ("Callback", CMPOWERNOTIFY_CALLBACK),
        ("Context", ctypes.c_void_p)
    ]

_power_callback_ref = None
_power_params_ref = None
_power_handle_ref = ctypes.c_void_p()

def _power_notify_callback(context, event_type, setting):
    global prebieha_prebudenie_zo_spanku, zariadenia_vypnute, varovanie_pipnute, cas_resetu_necinnosti
    if event_type in (0x0004, 0x0007, 0x0012):
        _invaliduj_siet_cache()
    if event_type == 0x0004:  # PBT_APMSUSPEND (Uspanie PC/notebooku)
        prebieha_prebudenie_zo_spanku = True
        cas_resetu_necinnosti = time.time()
        varovanie_pipnute = False
        print("\n[P] Systém prechádza do spánku. Nulujem časovač nečinnosti.")
    elif event_type in (0x0007, 0x0012):  # PBT_APMRESUMESUSPEND / PBT_APMRESUMEAUTOMATIC (Prebudenie)
        prebieha_prebudenie_zo_spanku = True
        zariadenia_vypnute = False
        cas_resetu_necinnosti = time.time()
        varovanie_pipnute = False
        print("\n[P] Systém sa prebudil zo spánku. Časovač nečinnosti začína od 0.")
    return 0

def registruj_sledovanie_spanku():
    global _power_callback_ref, _power_params_ref, _power_handle_ref
    try:
        _power_callback_ref = CMPOWERNOTIFY_CALLBACK(_power_notify_callback)
        _power_params_ref = DEVICE_NOTIFY_SUBSCRIBE_PARAMETERS(_power_callback_ref, None)
        ctypes.windll.powrprof.PowerRegisterSuspendResumeNotification(
            2,  # DEVICE_NOTIFY_CALLBACK
            ctypes.byref(_power_params_ref),
            ctypes.byref(_power_handle_ref)
        )
    except Exception:
        pass

def je_prihlasovacia_obrazovka():
    """Vráti True iba vtedy, ak je aktívna prihlasovacia/zamknutá obrazovka Windowsu (Winlogon)."""
    try:
        h_desk = ctypes.windll.user32.OpenInputDesktop(0, False, 0x0100)  # DESKTOP_SWITCHDESKTOP
        if h_desk == 0:
            return True
        ctypes.windll.user32.CloseDesktop(h_desk)
        return False
    except Exception:
        return False

def nastav_rezim_napajania(drzat_bdele):
    """Zabráni predčasnému uspaniu obrazovky/notebooku počas odpočtu pred vypnutím zariadení."""
    try:
        if drzat_bdele:
            # ES_CONTINUOUS (0x80000000) | ES_SYSTEM_REQUIRED (0x00000001) | ES_DISPLAY_REQUIRED (0x00000002)
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000003)
        else:
            # ES_CONTINUOUS (0x80000000) - uvoľnenie, štandardný spánok povolený
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
    except Exception:
        pass

# --- DETEKCIA SIETE A UDALOSTÍ ---
# Kontrola siete po štarte, po prebudení a VŽDY pri zmene IP adresy
# (vrátane prechodu "bez pripojenia" -> "pripojené na niektorú sieť").
# Žiadne volanie netsh/cmd.exe (nevyvoláva ikonu polohy "Network Command Shell").
# Doma sa po potvrdení už opakovane nepinguje až do zmeny IP / uspania / prebudenia.
# --- SSID cez priamu knižnicu wlanapi.dll (bez netsh/cmd.exe); volané len raz pri zmene siete ---
class _WLAN_GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]

class _DOT11_SSID(ctypes.Structure):
    _fields_ = [("uSSIDLength", ctypes.c_ulong), ("ucSSID", ctypes.c_ubyte * 32)]

class _WLAN_ASSOCIATION_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("dot11Ssid", _DOT11_SSID),
                ("dot11BssType", ctypes.c_int),
                ("dot11Bssid", ctypes.c_ubyte * 6),
                ("dot11PhyType", ctypes.c_int),
                ("uDot11PhyIndex", ctypes.c_ulong),
                ("wlanSignalQuality", ctypes.c_ulong),
                ("ulRxRate", ctypes.c_ulong),
                ("ulTxRate", ctypes.c_ulong)]

class _WLAN_CONNECTION_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("isState", ctypes.c_int),
                ("wlanConnectionMode", ctypes.c_int),
                ("strProfileName", ctypes.c_wchar * 256),
                ("wlanAssociationAttributes", _WLAN_ASSOCIATION_ATTRIBUTES)]

class _WLAN_INTERFACE_INFO(ctypes.Structure):
    _fields_ = [("InterfaceGuid", _WLAN_GUID),
                ("strInterfaceDescription", ctypes.c_wchar * 256),
                ("isState", ctypes.c_int)]

class _WLAN_INTERFACE_INFO_LIST(ctypes.Structure):
    _fields_ = [("dwNumberOfItems", ctypes.c_ulong),
                ("dwIndex", ctypes.c_ulong),
                ("InterfaceInfo", _WLAN_INTERFACE_INFO * 1)]

def get_wifi_ssid():
    """Vráti SSID aktívneho Wi-Fi pripojenia, alebo None (Ethernet / odpojené)."""
    try:
        wlan = ctypes.windll.wlanapi
        client = ctypes.c_void_p()
        ver = ctypes.c_ulong()
        if wlan.WlanOpenHandle(2, None, ctypes.byref(ver), ctypes.byref(client)) != 0:
            return None
        try:
            plist = ctypes.POINTER(_WLAN_INTERFACE_INFO_LIST)()
            if wlan.WlanEnumInterfaces(client, None, ctypes.byref(plist)) != 0:
                return None
            try:
                lst = plist.contents
                for i in range(lst.dwNumberOfItems):
                    itf = lst.InterfaceInfo[i]
                    size = ctypes.c_ulong()
                    data = ctypes.c_void_p()
                    # 7 = wlan_intf_opcode_current_connection
                    if wlan.WlanQueryInterface(client, ctypes.byref(itf.InterfaceGuid), 7,
                                               None, ctypes.byref(size), ctypes.byref(data), None) == 0:
                        try:
                            attrs = ctypes.cast(data, ctypes.POINTER(_WLAN_CONNECTION_ATTRIBUTES)).contents
                            if attrs.isState == 1:  # wlan_interface_state_connected
                                ss = attrs.wlanAssociationAttributes.dot11Ssid
                                n = min(ss.uSSIDLength, 32)
                                return bytes(ss.ucSSID[:n]).decode('utf-8', errors='ignore')
                        finally:
                            wlan.WlanFreeMemory(data)
            finally:
                wlan.WlanFreeMemory(plist)
        finally:
            wlan.WlanCloseHandle(client, None)
    except Exception:
        pass
    return None

# Sieť sa kontroluje LEN pri štarte, uspaní/prebudení (a počas 45 s tolerancie,
# kým sa Wi-Fi po prebudení pripojí). Žiadne periodické kontroly v slučke.
# Domáca sieť sa určuje primárne podľa SSID (HOME_SSIDS), Ethernet cez IP + ping.
# Manuálny režim z tray menu (doma / cudzia) má prednosť a nevolá žiadnu kontrolu.
CAS_OBNOVY_SIETE_PO_PREBUDENI = 45.0
rezim_siete = "auto"  # "auto" | "doma" | "cudzia" (manuálne prepnutie z ikony v lište)
_cached_siet = {"platny": False, "doma": False, "cas": -1e9}
_overuj_siet_do = 0.0

def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return None

_posledna_ip = get_local_ip()
_posledny_ssid = None
_treba_overit_ssid = True  # raz na štart, potom len pri prebudení / zmene IP

def _invaliduj_siet_cache():
    global _cached_siet, _overuj_siet_do, _treba_overit_ssid
    _cached_siet = {"platny": False, "doma": False, "cas": -1e9}
    _overuj_siet_do = time.time() + CAS_OBNOVY_SIETE_PO_PREBUDENI
    _treba_overit_ssid = True

def _skontroluj_zmenu_siete():
    """IP kontroluje každý cyklus (lokálne, bez procesu); SSID len pri
    reálnej zmene IP alebo po prebudení, nikdy periodicky."""
    global _posledna_ip, _posledny_ssid, _treba_overit_ssid
    ip = get_local_ip()
    zmena = (ip != _posledna_ip)
    if zmena:
        _posledna_ip = ip
    if zmena or _treba_overit_ssid:
        _posledny_ssid = get_wifi_ssid()
        _treba_overit_ssid = False
        if zmena:
            _invaliduj_siet_cache()
            _treba_overit_ssid = False  # SSID už je čerstvé
        return True
    return False

def is_on_home_network(force=False):
    global _cached_siet, _overuj_siet_do
    # Manuálny režim je nadradený – žiadna kontrola IP, SSID, polohy ani ping
    if rezim_siete == "doma":
        return True
    if rezim_siete == "cudzia":
        return False
    teraz = time.time()
    if not force and _cached_siet["platny"]:
        if _cached_siet["doma"]:
            return True  # raz sme doma -> už vôbec nič až do uspania/prebudenia
        if teraz >= _overuj_siet_do:
            return False  # mimo domova po grace okne -> už vôbec nič do prebudenia
        if teraz - _cached_siet["cas"] < 5.0:
            return False  # po prebudení ešte skúšame max. každých 5 s
    _skontroluj_zmenu_siete()
    doma = False
    ssid = _posledny_ssid
    ip = _posledna_ip
    if ssid:
        doma = ssid in HOME_SSIDS
    elif ip and ip.startswith(HOME_IP_PREFIX):
        try:
            res = subprocess.run(
                ["ping", "-n", "1", "-w", "300", DOMACE_ZARIADENIE_IP],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW
            )
            doma = res.returncode == 0
        except Exception:
            doma = False
    _cached_siet = {"platny": True, "doma": doma, "cas": teraz}
    if doma:
        _overuj_siet_do = 0.0  # doma je isté, žiadne ďalšie kontroly
    return doma

# --- INTEGROVANÝ SYSTÉM PRE ZACHYTÁVANIE CHÝB ---
def spracuj_a_zaloguj_chybu(titulok_chyby, detail_chyby=None, zobraziť_okno=True):
    try:
        priecinok = os.path.dirname(os.path.abspath(__file__))
        if not priecinok:
            priecinok = os.getcwd()
            
        cesta_k_logu = os.path.join(priecinok, "chyba_assistant_automation.txt")
        cas_chyby = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        with open(cesta_k_logu, "a", encoding="utf-8") as f:
            f.write(f"=== CHYBA DETEGOVANÁ: {cas_chyby} ===\n")
            f.write(f"Kontext: {titulok_chyby}\n")
            if detail_chyby:
                f.write(f"Detaily: {detail_chyby}\n")
            f.write(traceback.format_exc())
            f.write("\n" + "="*40 + "\n\n")
        
        if zobraziť_okno:
            kliknute = ctypes.windll.user32.MessageBoxW(
                None,
                f"V skripte PC Google Assistant Automation nastala chyba:\n{titulok_chyby}\n\nChcete otvoriť textový súbor s logom chýb?",
                "Chyba aplikácie - PC Google Assistant Automation",
                0x4 | 0x10
            )
            if kliknute == 6:
                os.startfile(cesta_k_logu)
            
    except Exception:
        pass

# --- LOGIKA PRE GRAFICKÉ IKONY (SYSTEM TRAY) ---
def vytvor_ikonu_blesku():
    img = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    body_blesku = [(35, 5), (15, 35), (32, 35), (25, 60), (48, 25), (30, 25)]
    draw.polygon(body_blesku, fill=(255, 215, 0, 255))
    return img

def vytvor_ikonu_zzz():
    img = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    
    try:
        font_V = ImageFont.truetype("arialbd.ttf", 38)
        font_M = ImageFont.truetype("arialbd.ttf", 26)
        font_S = ImageFont.truetype("arialbd.ttf", 18)
    except Exception:
        font_V = font_M = font_S = ImageFont.load_default()
    
    c1 = (0, 119, 182, 255)
    c2 = (0, 150, 199, 255)
    c3 = (72, 202, 228, 255)
    
    draw.text((28, 2), "Z", fill=c1, font=font_V)
    draw.text((14, 24), "z", fill=c2, font=font_M)
    draw.text((2, 44), "z", fill=c3, font=font_S)
    
    return img

IKONA_BLESK = vytvor_ikonu_blesku()
IKONA_ZZZ = vytvor_ikonu_zzz()

systemova_ikona = None
manualna_pauza = False
aktualny_typ_ikony = "blesk"

def nastav_ikonu(typ):
    global aktualny_typ_ikony
    if systemova_ikona and aktualny_typ_ikony != typ:
        systemova_ikona.icon = IKONA_ZZZ if typ == "zzz" else IKONA_BLESK
        aktualny_typ_ikony = typ

def ukonci_skript(icon, item):
    nastav_rezim_napajania(False)
    icon.stop()
    os._exit(0)

def restartuj_skript(icon, item):
    print("\n[R] Reštartujem skript...")
    nastav_rezim_napajania(False)
    try:
        icon.stop()
    except Exception:
        pass
    subprocess.Popen(
        [sys.executable, os.path.abspath(__file__)] + sys.argv[1:],
        creationflags=CREATE_NO_WINDOW
    )
    os._exit(0)

def prepni_pauzu(icon, item):
    global manualna_pauza, cas_resetu_necinnosti, varovanie_pipnute
    manualna_pauza = not manualna_pauza
    cas_resetu_necinnosti = time.time()
    varovanie_pipnute = False
    if manualna_pauza:
        print("\n[M] Manuálna pauza AKTIVOVANÁ. Automatizácia je pozastavené.")
        nastav_rezim_napajania(False)
        nastav_ikonu("zzz")
    else:
        print("\n[M] Manuálna pauza DEAKTIVOVANÁ. Automatizácia opäť beží.")

# Manuálne prepnutie režimu siete (nadradené automatickej detekcii)
def nastav_rezim_doma(icon, item):
    global rezim_siete, cas_resetu_necinnosti, varovanie_pipnute
    rezim_siete = "doma"
    cas_resetu_necinnosti = time.time()
    varovanie_pipnute = False
    nastav_ikonu("blesk")
    print("\n[S] Manuálny režim: DOMÁCA SIEŤ (kontrola siete/polohy vypnutá).")

def nastav_rezim_cudzia(icon, item):
    global rezim_siete, cas_resetu_necinnosti, varovanie_pipnute
    rezim_siete = "cudzia"
    cas_resetu_necinnosti = time.time()
    varovanie_pipnute = False
    nastav_ikonu("zzz")
    nastav_rezim_napajania(False)
    print("\n[S] Manuálny režim: CUDSIA SIEŤ (kontrola siete/polohy vypnutá).")

def nastav_rezim_auto(icon, item):
    global rezim_siete, cas_resetu_necinnosti, varovanie_pipnute
    rezim_siete = "auto"
    _invaliduj_siet_cache()  # hneď raz overí aktuálnu sieť
    cas_resetu_necinnosti = time.time()
    varovanie_pipnute = False
    print("\n[S] Automatické prepínanie sietí AKTIVOVANÉ.")

def spustis_systémovú_lištu():
    global systemova_ikona, aktualny_typ_ikony
    try:
        na_domacej = is_on_home_network()
        startovacia_ikona = IKONA_BLESK if na_domacej else IKONA_ZZZ
        aktualny_typ_ikony = "blesk" if na_domacej else "zzz"

        menu = pystray.Menu(
            pystray.MenuItem('Google Assistant Automatizácia', lambda: None, enabled=False),
            pystray.MenuItem('Pozastaviť (Spiaci režim)', prepni_pauzu, checked=lambda item: manualna_pauza),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem('Som na domácej sieti', nastav_rezim_doma, radio=True, checked=lambda item: rezim_siete == "doma"),
            pystray.MenuItem('Som na cudzej sieti', nastav_rezim_cudzia, radio=True, checked=lambda item: rezim_siete == "cudzia"),
            pystray.MenuItem('Automatické prepínanie sietí', nastav_rezim_auto, radio=True, checked=lambda item: rezim_siete == "auto"),
            pystray.MenuItem('Reštartovať skript', restartuj_skript),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem('Ukončiť skript', ukonci_skript),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(f'Verzia: {VERZIA_SKRIPTU}', lambda: None, enabled=False)
        )
        systemova_ikona = pystray.Icon("AssistantAutomation", startovacia_ikona, f"PC Google Assistant Automation (v{VERZIA_SKRIPTU})", menu)
        systemova_ikona.run_detached()
    except Exception as e:
        spracuj_a_zaloguj_chybu("Zlyhala inicializácia ikony v lište (System Tray)", str(e))

def get_idle_time():
    try:
        lii = LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
        ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii))
        aktualny_tick = ctypes.windll.kernel32.GetTickCount()
        millis = (aktualny_tick - lii.dwTime) & 0xFFFFFFFF
        return millis / 1000.0
    except Exception as e:
        spracuj_a_zaloguj_chybu("Chyba pri zisťovaní času nečinnosti systému", str(e))
        return 0.0

def is_audio_playing():
    """Vrati True len keď nejaká aplikácia reálne prehráva zvuk.
    Aktívna, ale tichá/pauznutá session (peak 0) sa nepovažuje za prehrávanie."""
    try:
        sessions = AudioUtilities.GetAllSessions()
        for session in sessions:
            if session.State != 1:
                continue
            if session.Process and session.Process.name() == "System Interrupts":
                continue
            try:
                meter = session._ctl.QueryInterface(IAudioMeterInformation)
                # Krátke vzorkovanie: hudba/video má nenulový peak, pauza je tichá.
                for _ in range(5):
                    peak = float(meter.GetPeakValue() or 0.0)
                    if peak > 0.0005:
                        return True
                    time.sleep(0.12)
                # Session je "active", ale dlhodobo tichá -> pauza/ticho, neblokuj.
            except Exception:
                # Ak sa peak nedá prečítať, radšej zachovaj bezpečné pôvodné správanie.
                return True
        return False
    except Exception:
        return False

def is_assistant_running():
    try:
        output = subprocess.check_output("tasklist", shell=True, text=True, creationflags=CREATE_NO_WINDOW)
        return "Google Assistant.exe" in output
    except Exception:
        return False

def je_tma():
    try:
        teraz = datetime.now()
        mesiac = teraz.month
        if mesiac not in SLNKO_KALENDAR:
            return True
        (vychod_h, vychod_m), (zapad_h, zapad_m) = SLNKO_KALENDAR[mesiac]
        aktualne_minuty = teraz.hour * 60 + teraz.minute
        minuty_vychod = vychod_h * 60 + vychod_m
        minuty_zapad = zapad_h * 60 + zapad_m
        return aktualne_minuty < minuty_vychod or aktualne_minuty > minuty_zapad
    except Exception as e:
        spracuj_a_zaloguj_chybu("Chyba pri výpočte svetelných podmienok", str(e))
        return True

def posli_sekvenciu_prikazov(prikazy):
    try:
        if not is_on_home_network():
            print("[!] PC nie je na domácej sieti. Príkazy do asistenta sa preskakujú.")
            return

        if not os.path.exists(CESTA_K_ASISTENTOVI):
            spracuj_a_zaloguj_chybu("Google Assistant nebol nájdený na zadanej ceste", CESTA_K_ASISTENTOVI, zobraziť_okno=False)
            return

        # Kontrola výhradne bodu (0, 0), plne kompatibilná aj s viacerými monitormi nad sebou
        mx, my = pyautogui.position()
        if mx == 0 and my == 0:
            pyautogui.moveTo(200, 200)

        if not is_assistant_running():
            print("Google Assistant je úplne vypnutý. Spúšťam Fázu 1 (Štart na pozadí)...")
            subprocess.Popen(CESTA_K_ASISTENTOVI, creationflags=CREATE_NO_WINDOW)
            print(f"Čakám {DELAY_START_POZADIE} sekúnd na načítanie do systémovej lišty...")
            time.sleep(DELAY_START_POZADIE)
            
            print("Spúšťam Fázu 2 (Otvorenie grafického okna)...")
            subprocess.Popen(CESTA_K_ASISTENTOVI, creationflags=CREATE_NO_WINDOW)
            print(f"Čakám {DELAY_VYKRESLENIE} sekúnd na vykreslenie okna...")
            time.sleep(DELAY_VYKRESLENIE)
        else:
            print("Google Assistant beží na pozadí. Prebúdzam okno...")
            subprocess.Popen(CESTA_K_ASISTENTOVI, creationflags=CREATE_NO_WINDOW)
            print(f"Čakám {DELAY_PREBUDENIE} sekundy na otvorenie okna...")
            time.sleep(DELAY_PREBUDENIE)
        
        # Počkáme, kým sa okno Asistenta reálne objaví (ak bolo po dlhej nečinnosti odložené v swape)
        hwnd = 0
        for _ in range(16):
            hwnd = ctypes.windll.user32.FindWindowW(None, NAZOV_OKNA)
            if hwnd and ctypes.windll.user32.IsWindowVisible(hwnd):
                break
            time.sleep(0.5)

        if not hwnd:
            print("[!] Nenašiel som okno podľa názvu. Prerušujem proces.")
            return

        print("Zameriavam okno Asistenta...")
        for pokus in range(3):
            pyautogui.press('alt')
            time.sleep(0.2)
            if ctypes.windll.user32.IsIconic(hwnd):
                ctypes.windll.user32.ShowWindow(hwnd, 9)
            if not ctypes.windll.user32.IsWindowVisible(hwnd):
                ctypes.windll.user32.ShowWindow(hwnd, 5)
            ctypes.windll.user32.SetForegroundWindow(hwnd)
            time.sleep(0.6)
            if ctypes.windll.user32.GetForegroundWindow() == hwnd:
                break
        
        for index, prikaz in enumerate(prikazy, 1):
            aktualne_hwnd = ctypes.windll.user32.GetForegroundWindow()
            if aktualne_hwnd != hwnd:
                print("[!] Okno Asistenta stratilo fokus. Zastavujem písanie.")
                break
            
            print(f"[{index}/{len(prikazy)}] Píšem príkaz: {prikaz}")
            pyautogui.write(prikaz, interval=DELAY_PISANIE)
            pyautogui.press('enter')
            
            print(f"Čakám {DELAY_MEDZI_PRIKAZMI} sekundy na vykonanie...")
            time.sleep(DELAY_MEDZI_PRIKAZMI)
        
        print("Zatváram grafické okno aplikácie (Alt+F4)...")
        aktualne_hwnd = ctypes.windll.user32.GetForegroundWindow()
        if aktualne_hwnd == hwnd:
            pyautogui.hotkey('alt', 'f4')
            print("Všetky príkazy odoslané, okno upratané.")
            
    except pyautogui.FailSafeException:
        print("[!] Aktivovaná záchranná brzda PyAutoGUI. Prerušujem odosielanie.")
    except Exception as e:
        spracuj_a_zaloguj_chybu("Chyba počas simulácie stláčania kláves", str(e))

# --- ČÍTANIE ODPOVEDE ASISTENTA CEZ UI AUTOMATION (comtypes, bez ďalších závislostí) ---
try:
    _UIA_MOD = comtypes.client.GetModule("UIAutomationCore.dll")
    _UIA_ROOT = comtypes.client.CreateObject(_UIA_MOD.CUIAutomation8)
except Exception:
    _UIA_MOD = None
    _UIA_ROOT = None

def norm_text(s):
    """Odstráni diakritiku a prevedie na malé písmená."""
    try:
        return "".join(
            c for c in unicodedata.normalize("NFKD", s or "")
            if not unicodedata.combining(c)
        ).lower()
    except Exception:
        return (s or "").lower()

def uia_texty_okna(hwnd):
    """Vráti textové prvky viditeľného okna cez Windows UI Automation."""
    if not _UIA_ROOT or not hwnd or not ctypes.windll.user32.IsWindowVisible(hwnd):
        return []
    out = []
    try:
        el = _UIA_ROOT.ElementFromHandle(hwnd)
        cond = _UIA_ROOT.CreateTrueCondition()
        items = el.FindAll(_UIA_MOD.TreeScope_Descendants, cond)
        for i in range(items.Length):
            try:
                t = items.GetElement(i).CurrentName
                if t and t.strip():
                    out.append(t)
            except Exception:
                pass
    except Exception:
        pass
    return out

def otvor_okno_asistenta():
    """Otvorí okno Asistenta a vráti jeho handle (0 pri zlyhaní)."""
    try:
        if not os.path.exists(CESTA_K_ASISTENTOVI):
            return 0
        if not is_assistant_running():
            subprocess.Popen(CESTA_K_ASISTENTOVI, creationflags=CREATE_NO_WINDOW)
            time.sleep(DELAY_START_POZADIE)
            subprocess.Popen(CESTA_K_ASISTENTOVI, creationflags=CREATE_NO_WINDOW)
            time.sleep(DELAY_VYKRESLENIE)
        else:
            subprocess.Popen(CESTA_K_ASISTENTOVI, creationflags=CREATE_NO_WINDOW)
            time.sleep(DELAY_PREBUDENIE)
        hwnd = 0
        for _ in range(16):
            hwnd = ctypes.windll.user32.FindWindowW(None, NAZOV_OKNA)
            if hwnd and ctypes.windll.user32.IsWindowVisible(hwnd):
                break
            time.sleep(0.5)
        if not hwnd:
            return 0
        for _ in range(3):
            pyautogui.press('alt')
            time.sleep(0.2)
            if ctypes.windll.user32.IsIconic(hwnd):
                ctypes.windll.user32.ShowWindow(hwnd, 9)
            if not ctypes.windll.user32.IsWindowVisible(hwnd):
                ctypes.windll.user32.ShowWindow(hwnd, 5)
            ctypes.windll.user32.SetForegroundWindow(hwnd)
            time.sleep(0.6)
            if ctypes.windll.user32.GetForegroundWindow() == hwnd:
                break
        return hwnd
    except Exception:
        return 0

def odosli_prikaz_do_okna(hwnd, text):
    if not hwnd or ctypes.windll.user32.GetForegroundWindow() != hwnd:
        return False
    try:
        pyautogui.write(text, interval=DELAY_PISANIE)
        pyautogui.press('enter')
        return True
    except Exception:
        return False

def zatvor_okno_asistenta(hwnd):
    try:
        if hwnd and ctypes.windll.user32.GetForegroundWindow() == hwnd:
            pyautogui.hotkey('alt', 'f4')
    except Exception:
        pass

# --- PAMÄŤ HUDBY (striktne rozpoznávanie, v1.39) ---
def zapis_hudba_log(sprava):
    try:
        with open(LOG_HUDBY, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {sprava}\n")
    except Exception:
        pass

def nacitaj_stav_hudby():
    """Načíta zo súboru, či pred posledným vypnutím hrala hudba."""
    global hrala_hudba_pred_vypnutim
    try:
        if os.path.exists(SUBOR_STAV_HUDBY):
            with open(SUBOR_STAV_HUDBY, "r", encoding="utf-8") as f:
                data = json.load(f)
            hrala_hudba_pred_vypnutim = bool(data.get("hrala_hudba", False))
            zapis_hudba_log(f"Načítaná pamäť: hrala_hudba={hrala_hudba_pred_vypnutim}")
        else:
            hrala_hudba_pred_vypnutim = False
    except Exception:
        hrala_hudba_pred_vypnutim = False
    return hrala_hudba_pred_vypnutim

def uloz_stav_hudby(hrala, odpoved=""):
    """Uloží do súboru, či hudba hrala. Vydrží aj reštart skriptu."""
    global hrala_hudba_pred_vypnutim
    try:
        hrala_hudba_pred_vypnutim = bool(hrala)
        data = {
            "hrala_hudba": bool(hrala),
            "cas": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "odpoved_asistenta": (odpoved or "")[:300]
        }
        with open(SUBOR_STAV_HUDBY, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        zapis_hudba_log(f"Uložené: hrala_hudba={hrala}; odpoveď={odpoved[:120]!r}")
    except Exception as e:
        zapis_hudba_log(f"CHYBA uloženia pamäte hudby: {e}")

def je_odpoved_o_hudbe(odpoved):
    """True LEN pre reálnu odpoveď o prehrávaní ('interpret | skladba' alebo
    krátke 'playing <názov>'). Voľné vety / faktické odpovede nie sú hudba."""
    t = norm_text(odpoved or "")
    if not t:
        return False
    if any(n in t for n in NEHRA_ANSWER):
        return False
    if any(ig in t for ig in IGNOROVANE_ODPOVEDE_HUDBY):
        return False
    if "|" in t:
        # Skutočné 'interpret | skladba': krátke názvy (max. 7 slov na časť), bez koncovej bodky
        casti = [c.strip() for c in t.split("|") if c.strip()]
        if len(casti) >= 2 and all(1 <= len(c.split()) <= 7 and not c.endswith(".") for c in casti):
            return True
    if t.startswith("playing ") and len(t.split()) <= 8 and not t.endswith("."):
        return True
    return False

def zisti_stav_hudby_pred_vypnutim():
    """Opýta sa Asistenta na aktuálne prehrávanie a uloží výsledok do pamäte.
    Vráti True/False alebo None (neisté - pamäť sa nemení)."""
    if not PRIKAZ_OTAZKA_HUDBY or not is_on_home_network():
        return False
    hwnd = otvor_okno_asistenta()
    if not hwnd:
        zapis_hudba_log("CHYBA: nepodarilo sa otvoriť okno Asistenta pre dotaz na hudbu.")
        return None
    try:
        pred = {norm_text(t) for t in uia_texty_okna(hwnd) if t and t.strip()}
        if not odosli_prikaz_do_okna(hwnd, PRIKAZ_OTAZKA_HUDBY):
            return None
        time.sleep(6.0)
        hwnd = ctypes.windll.user32.FindWindowW(None, NAZOV_OKNA) or hwnd
        after = {norm_text(t) for t in uia_texty_okna(hwnd) if t and t.strip()}
        nove = [t for t in after - pred if t.strip()]

        if any("tokens expired" in t or "invalid grant" in t for t in nove):
            zapis_hudba_log("Dotaz na hudbu zlyhal kvôli tokenu - pamäť nemením.")
            return None

        odpoved = " | ".join(
            t for t in nove
            if not any(ig in t for ig in IGNOROVANE_ODPOVEDE_HUDBY)
        ).strip()
        if not odpoved:
            joined = norm_text(" ".join(after))
            if any(n in joined for n in NEHRA_ANSWER):
                odpoved = "i can't find anything playing right now."
            else:
                zapis_hudba_log("Asistent nevrátil novú odpoveď - pamäť nemením.")
                return None

        hrala = je_odpoved_o_hudbe(odpoved)
        zapis_hudba_log(f"Odpoveď na '{PRIKAZ_OTAZKA_HUDBY}': {odpoved[:160]!r} -> hrala={hrala}")
        uloz_stav_hudby(hrala, odpoved)
        return hrala
    except Exception as e:
        zapis_hudba_log(f"CHYBA zisťovania hudby: {e}")
        return None
    finally:
        zatvor_okno_asistenta(ctypes.windll.user32.FindWindowW(None, NAZOV_OKNA) or hwnd)

# Štart prostredia
riadenie_konzoly()
registruj_sledovanie_spanku()
spustis_systémovú_lištu()
print(f"PC Google Assistant Automation (v{VERZIA_SKRIPTU}) s ikonou v lište spustený...")

mimo_domova_rezim = False
pocet_zlyhani_siete = 0
cas_posledneho_vypnutia = 0.0
nacitaj_stav_hudby()
cas_resetu_necinnosti = time.time()
last_loop_time = time.time()

try:
    while True:
        current_time = time.time()
        time_diff = current_time - last_loop_time
        
        # 1. Detekcia dlhého spánku notebooku (> 15 sekúnd zamrznutia cyklu)
        if time_diff > 15.0:
            print(f"\n[!] Detegované prebudenie zo spánku (pauza {int(time_diff)}s). Nulujem časovač nečinnosti.")
            prebieha_prebudenie_zo_spanku = True
            zariadenia_vypnute = False
            varovanie_pipnute = False
            cas_resetu_necinnosti = time.time()
            _invaliduj_siet_cache()
            last_loop_time = time.time()
            time.sleep(1)
            continue
            
        last_loop_time = current_time

        # 2. Ak sa PC práve prebudil zo spánku a používateľ je ešte na prihlasovacej obrazovke, držíme časovač na 0
        if prebieha_prebudenie_zo_spanku:
            if je_prihlasovacia_obrazovka():
                cas_resetu_necinnosti = time.time()
                varovanie_pipnute = False
                time.sleep(1)
                last_loop_time = time.time()
                continue
            else:
                # Používateľ sa práve prihlásil na pracovnú plochu -> spúšťame čistý odpočet od 0s
                prebieha_prebudenie_zo_spanku = False
                zariadenia_vypnute = False
                varovanie_pipnute = False
                cas_resetu_necinnosti = time.time()

        # 3. Manuálna pauza cez ikonu v lište
        if manualna_pauza:
            nastav_rezim_napajania(False)
            nastav_ikonu("zzz")
            cas_resetu_necinnosti = time.time()
            varovanie_pipnute = False
            time.sleep(1)
            last_loop_time = time.time()
            continue

        # 4. Kontrola domácej siete (po prebudení/štarte; doma sa už opakovať nebude)
        if not is_on_home_network():
            pocet_zlyhani_siete += 1
            if not mimo_domova_rezim and pocet_zlyhani_siete >= 3:
                print("\n[i] Zistená cudzia sieť / mimo domova. Prepínam do spánkového režimu.")
                mimo_domova_rezim = True
            
            if mimo_domova_rezim:
                nastav_rezim_napajania(False)
                nastav_ikonu("zzz")
                cas_resetu_necinnosti = time.time()
                zariadenia_vypnute = False
                varovanie_pipnute = False
                time.sleep(5)
                last_loop_time = time.time()
                continue
        else:
            pocet_zlyhani_siete = 0
            if mimo_domova_rezim:
                print("\n[*] Návrat na domácu sieť! Obnovujem aktívne sledovanie od 0s...")
                mimo_domova_rezim = False
                zariadenia_vypnute = False
                varovanie_pipnute = False
                cas_resetu_necinnosti = time.time()
                nastav_ikonu("blesk")
            
        raw_idle_sec = get_idle_time()
        audio_active = is_audio_playing()

        # Efektívny čas nečinnosti: menšia hodnota z fyzickej nečinnosti myši/klávesnice a času od pripojenia/prebudenia
        idle_sec = min(raw_idle_sec, time.time() - cas_resetu_necinnosti)
        
        if not zariadenia_vypnute:
            nastav_ikonu("blesk")
            # Počas aktívneho sledovania doma nedovolíme, aby zhasnutie obrazovky predčasne uspalo skript pred limitom
            nastav_rezim_napajania(True)
            
            # --- ZVUKOVÉ UPOZORNENIE (1 MINÚTU PRED SPUSTENÍM PRÍKAZOV) ---
            CAS_VAROVANIA = max(5, LIMIT_NECINNOSTI - 60)
            
            if idle_sec >= CAS_VAROVANIA and idle_sec < LIMIT_NECINNOSTI and not audio_active:
                if not varovanie_pipnute:
                    winsound.Beep(1000, 200)
                    time.sleep(0.1)
                    winsound.Beep(1200, 300)
                    varovanie_pipnute = True
                    print("\n[!] Upozornenie: O 1 minútu sa spustí sekvencia príkazov pri nečinnosti.")
            
            if idle_sec < CAS_VAROVANIA:
                varovanie_pipnute = False

            # --- SPUSTENIE PRÍKAZOV PO DOSIAHNUTÍ LIMITU NEČINNOSTI ---
            if idle_sec >= LIMIT_NECINNOSTI and not audio_active:
                print(f"\n[!] Zistená nečinnosť ({int(idle_sec)}s) a ticho. Odosielam príkazy do Google Assistant...")
                try:
                    zisti_stav_hudby_pred_vypnutim()
                except Exception as e:
                    zapis_hudba_log(f"CHYBA pri zisťovaní hudby pred vypnutím: {e}")
                posli_sekvenciu_prikazov(ZOZNAM_VYPNUTIE)
                
                zariadenia_vypnute = True
                varovanie_pipnute = False
                cas_resetu_necinnosti = time.time()
                cas_posledneho_vypnutia = time.time()
                last_loop_time = time.time()
                # Po odoslaní vypínacích príkazov uvoľníme režim napájania, aby mohol monitor/notebook bežne zhasnúť
                nastav_rezim_napajania(False)
                print("-> Príkazy pri nečinnosti odoslané. Čakám na návrat k PC...")
                
        else:
            nastav_ikonu("blesk")
            nastav_rezim_napajania(False)
            varovanie_pipnute = False
            
            # Kontrola: Po vypršaní 10-sekundovej ochrannej lehoty od vypnutia reaguj na pohyb myšou
            if (time.time() - cas_posledneho_vypnutia) > OCHRANA_PO_VYPNUTI:
                if raw_idle_sec < 3.0: 
                    print("\n[*] Detegovaný návrat k PC! Skladám príkazy na zapnutie...")
                    print("[~] Čakám 3 sekundy na prebudenie grafického prostredia Windowsu...")
                    
                    for _ in range(3):
                        time.sleep(1)
                        last_loop_time = time.time()
                    
                    prikazy_zapnutie = list(ZOZNAM_ZAPNUTIE_ZAKLAD)
                    
                    if je_tma():
                        print("[~] Podľa kalendára je vonku tma. Pridávam príkazy pre nočný režim / osvetlenie.")
                        prikazy_zapnutie.extend(ZOZNAM_ZAPNUTIE_TMA)
                    else:
                        print("[~] Podľa kalendára je vonku svetlo. Príkazy pre tmu vynechávam.")
                        
                    if hrala_hudba_pred_vypnutim and PRIKAZ_ZAPNUTIE_HUDBY:
                        prikazy_zapnutie.append(PRIKAZ_ZAPNUTIE_HUDBY)
                    posli_sekvenciu_prikazov(prikazy_zapnutie)
                    
                    zariadenia_vypnute = False
                    cas_resetu_necinnosti = time.time()
                    last_loop_time = time.time()
                    print("-> Zariadenia sú opäť zapnuté. Prepínam na sledovanie nečinnosti...")
                    
                    for _ in range(3):
                        time.sleep(1)
                        last_loop_time = time.time()
                
        time.sleep(1)

except Exception as e:
    nastav_rezim_napajania(False)
    spracuj_a_zaloguj_chybu("Kritická chyba hlavného monitorovacieho cyklu.", str(e))
    os._exit(1)