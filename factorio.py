import socket

def info(msg):
    print(f"{msg}")


def hexdump(data, width=16):
    for i in range(0, len(data), width):
        chunk = data[i:i + width]
        hexs = " ".join(f"{b:02x}" for b in chunk)
        asc = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        print(f"{i:04x}  {hexs:<{width * 3}}  {asc}")


def read_lp_string(buf, offset):
    """
    读取普通 Length-Prefixed 字符串
    结构: [len:1][string][4 bytes garbage]
    返回: (字符串, 新偏移量)
    """
    if offset >= len(buf):
        return None, offset
    ln = buf[offset]
    offset += 1
    s = buf[offset:offset + ln].decode("utf-8", errors="replace")
    offset += ln

    return s, offset

def read_mod_string(buf, offset):
    """
    读取 mod 字符串
    结构: [len:1][mod_name][ver_major:1][ver_minor:1][ver_patch:1][4 bytes garbage]
    返回: (mod_name+version字符串, 新偏移量)
    """
    if offset >= len(buf):
        return None, offset

    ln = buf[offset]
    offset += 1

    mod_name = buf[offset:offset + ln].decode("utf-8", errors="replace")
    offset += ln

    # 读取版本号
    ver_major, ver_minor, ver_patch = buf[offset:offset + 3]
    version = f"{ver_major}.{ver_minor}.{ver_patch}"
    offset += 3

    # 丢弃 4 字节未知数据
    offset += 4

    return f"{mod_name} {version}", offset

def read_lp_list(buf, offset):
    """
    读取一个 LP-String 列表
    结构:
    [count:1][len:1][str][len:1][str]...
    返回:
        list of strings, 新 offset
    """
    if offset >= len(buf):
        return [], offset

    count = buf[offset]
    offset += 1
    items = []

    info(f"LP-List count = {count}")

    for i in range(count):
        if offset >= len(buf):
            info(f"Warning: reached end of buffer at index {i}")
            break
        s, offset = read_lp_string(buf, offset)
        if s is not None:
            items.append(s)
            info(f"List item[{i}] = {s}")
        else:
            info(f"List item[{i}] = None")
            break

    return items, offset


def read_mod_list(buf, offset):
    """
    读取 mod 列表
    结构:
    [count:1][mod1][mod2]...
    mod = [len:1][mod_name][ver_major:1][ver_minor:1][ver_patch:1][4 bytes unknown]
    返回:
        list of (mod_name, version), 新 offset
    """
    if offset >= len(buf):
        return [], offset

    count = buf[offset]
    offset += 1
    mods = []

    info(f"Mod count = {count}")

    for i in range(count):
        if offset >= len(buf):
            info(f"Warning: reached end of buffer at mod index {i}")
            break

        ln = buf[offset]
        offset += 1

        if offset + ln + 3 > len(buf):
            info(f"Warning: not enough bytes for mod index {i}, stop parsing")
            break

        mod_name = buf[offset:offset + ln].decode("utf-8", errors="replace")
        offset += ln

        ver_major, ver_minor, ver_patch = buf[offset:offset + 3]
        version = f"{ver_major}.{ver_minor}.{ver_patch}"
        offset += 3

        # 跳过 4 字节未知数据
        if offset + 4 <= len(buf):
            offset += 4
        else:
            offset = len(buf)

        mods.append((mod_name, version))
        info(f"Mod[{i}] = {mod_name} {version}")

    return mods, offset

def query_server(ip, port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(3)

    info(f"Send probe 0x10 -> {ip}:{port}")
    sock.sendto(b"\x10", (ip, port))

    packets = []
    try:
        while True:
            data, addr = sock.recvfrom(4096)
            info(f"Recv {len(data)} bytes from {addr}")
            packets.append(data)
    except socket.timeout:
        pass

    sock.close()
    return packets


def merge_packets(packets):
    payload = packets[0]
    for pkt in packets[1:]:
        info(f"Strip fragment header: {pkt[:4].hex()}")
        payload += pkt[4:]
    return payload

def parse_factorio_info(buf, addr, port):
    info(f"Total payload = {len(buf)} bytes")
    hexdump(buf)

    offset = 0

    # header
    offset += 8

    # 00 00 00 00 00 00 00 00
    offset += 8

    # Server name
    server_name, offset = read_lp_string(buf, offset)
    info(f"Server name = {server_name}")

    # B G
    offset += 7

    # 服务器描述
    server_desc, offset = read_lp_string(buf, offset)
    info(f"Server description = {server_desc}")
    offset += 4

    # 跳过固定 4 个 00，到服务器地址
    offset += 4

    # 读取服务器地址
    server_addr, offset = read_lp_string(buf, offset)
    info(f"Server address = {server_addr}")

    # 4 - 1 其实我感觉应该是先用1位表示长度数据的长度 再读长度数据表示mod列表的长度 不管了反正能用
    offset += 3

    # Mods 列表（用新的 read_mod_list）
    info(f"Mods:")
    mods, offset = read_mod_list(buf, offset)

    # tag列表
    info(f"Tags:")
    tags, offset = read_lp_list(buf, offset)

    # 玩家列表
    info(f"Players:")
    players, offset = read_lp_list(buf, offset)

if __name__ == "__main__":
    IP = "new.xem8k5.top"
    # IP = "127.0.0.1"
    PORT = 34197

    packets = query_server(IP, PORT)
    if not packets:
        print("No response")
        exit(1)

    payload = merge_packets(packets)
    parse_factorio_info(payload, IP, PORT)

