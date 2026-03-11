import socket
import threading

HOST = "0.0.0.0"   # ascultă pe toate interfețele
PORT = 6000        # port TCP

# listează toate nivelurile
MAZES = [
    [
        "##########",
        "#S.......#",
        "#.####.#.#",
        "#.#..#.#.#",
        "#.#.##.#.#",
        "#...#...E#",
        "###.###.##",
        "#...#....#",
        "#.#.####.#",
        "##########",
    ],
    [
        "##########",
        "#S.......#",
        "#.######.#",
        "#......#.#",
        "######.#.#",
        "#......#.#",
        "#.######.#",
        "#.#....#E#",
        "#.#.####.#",
        "##########",
    ],
    [
        "############",
        "#S.....#...#",
        "#.###.#.#..#",
        "#...#.#.#.##",
        "###.#.#.#..#",
        "#...#...#..#",
        "#.#####.#.##",
        "#.......#..#",
        "#.#####.##.#",
        "#.....#E#..#",
        "###.#....#.#",
        "############",
    ],
    [
        "############",
        "#S..#.....E#",
        "##.#.###.#.#",
        "#..#.#...#.#",
        "#.##.#.#.#.#",
        "#....#.#.#.#",
        "####.#.#.#.#",
        "#....#...#.#",
        "#.######.#.#",
        "#........#.#",
        "#.########.#",
        "############",
    ],
    [
        "##############",
        "#S...........#",
        "##.##.#.####.#",
        "#....#.#....##",
        "#.####.#.##.##",
        "#......#.#..##",
        "#.######.#.###",
        "#.#....#.#...#",
        "#.#.##.#.###.#",
        "#......#.....#",
        "#.#.#.######.#",
        "#.#....E...#.#",
        "#.##########.#",
        "##############",
    ],
]

# cheia = nume jucator, valoarea = dict(level=int, pos=(row, col))
player_state = {}

clients = []       # listă cu socket-urile clienților
player_lock = threading.Lock()
udp_targets = []   # (ip, port) pentru broadcast pozitii


def find_char(maze, target):
    # caută în matricea labirintului primul caracter egal cu target
    for r, row in enumerate(maze):
        for c, val in enumerate(row):
            if val == target:
                return (r, c)
    return None


def send_level(conn, level_idx):
    # trimite info si grila unui nivel la client
    maze = MAZES[level_idx]
    start_pos = find_char(maze, "S") or (1, 1)

    conn.sendall(f"LEVEL {level_idx + 1}\n".encode())
    maze_text = "\n".join(maze)
    conn.sendall(f"MAZE {len(maze)} {len(maze[0])}\n{maze_text}\n".encode())
    conn.sendall(f"START {start_pos[0]} {start_pos[1]}\n".encode())
    return start_pos


def broadcast_positions(udp_sock):
    """Trimite pozitiile tuturor jucatorilor prin UDP la toti clientii cunoscuti."""
    with player_lock:
        if not udp_targets:  # dacă nu avem ascultători UDP, iesim
            return
        payload_lines = [f"STATE {len(player_state)}"]  # prima linie raportează cati jucători sunt
        for name, st in player_state.items():
            r, c = st["pos"]
            payload_lines.append(f"{name} {st['level'] + 1} {r} {c}")  # nume, nivel, poziție
        payload = "\n".join(payload_lines).encode() 
        targets = list(udp_targets) 

    for target in targets:
        try:
            udp_sock.sendto(payload, target)
        except OSError:
            continue


def handle_client(conn, addr, udp_sock):
    print(f"[NEW CONNECTION] {addr} conectat.")  # log noul client
    
    # trimitem mesaj introductiv
    conn.sendall(b"Te-ai conectat la Maze Escape Server!\n")
    player_name = None
    udp_port = None
    conn_file = conn.makefile("r")

    try:
        for raw_line in conn_file:
            message = raw_line.strip()
            print(f"[RECV] {addr}: {message}")

            # Comanda JOIN
            if message.startswith("JOIN"):
                parts = message.split(" ", 1)
                if len(parts) < 2:
                    conn.sendall(b"ERROR: missing name\n")
                    continue

                _, name = parts
                player_name = name  # memorăm numele pentru conexiunea curentă
                print(f"[INFO] {addr} jucator conectat ca: {player_name}")
                conn.sendall(f"WELCOME {player_name}\n".encode())

                start_pos = send_level(conn, 0)  # trimitem nivelul 1 și poziția de start
                with player_lock:
                    player_state[player_name] = {"level": 0, "pos": start_pos}
                broadcast_positions(udp_sock)

            elif message.startswith("UDPPORT"):
                parts = message.split()
                if len(parts) != 2:
                    conn.sendall(b"INVALID COMMAND\n")
                    continue
                try:
                    port_val = int(parts[1])
                except ValueError:
                    conn.sendall(b"INVALID COMMAND\n")
                    continue
                with player_lock:
                    target = (addr[0], port_val)
                    udp_port = port_val  # ținem minte portul UDP al clientului
                    if target not in udp_targets:
                        udp_targets.append(target)  # adăugăm destinația la broadcast
                broadcast_positions(udp_sock)

            elif message.startswith("MOVE"):
                if not player_name:
                    conn.sendall(b"INVALID COMMAND\n")
                    continue

                parts = message.split(" ")
                if len(parts) < 2:
                    conn.sendall(b"INVALID COMMAND\n")
                    continue

                direction = parts[1]

                with player_lock:
                    state = player_state.get(player_name)
                    if not state:
                        conn.sendall(b"ERROR: unknown player\n")
                        continue
                    row, col = state["pos"]  # poziția curentă
                    level_idx = state["level"]  # nivelul curent

                current_maze = MAZES[level_idx]  # harta nivelului actual
                print(f"[MOVE] {player_name} la ({row}, {col}) vrea {direction}")

                if direction == "UP":
                    new_r, new_c = row - 1, col
                elif direction == "DOWN":
                    new_r, new_c = row + 1, col
                elif direction == "LEFT":
                    new_r, new_c = row, col - 1
                elif direction == "RIGHT":
                    new_r, new_c = row, col + 1
                else:
                    conn.sendall(b"INVALID COMMAND\n")
                    continue

                # validare limite
                if not (0 <= new_r < len(current_maze) and 0 <= new_c < len(current_maze[0])):
                    print("[MOVE] iesire din labirint -> INVALID")
                    conn.sendall(b"INVALID\n")
                    continue

                tile = current_maze[new_r][new_c]  
                print(f"[MOVE] noua pozitie ({new_r}, {new_c}), tile='{tile}'")

                if tile == "#":
                    print("[MOVE] lovit perete -> INVALID")
                    conn.sendall(b"INVALID\n")
                else:
                    with player_lock:
                        state = player_state.get(player_name)
                        if state:
                            state["pos"] = (new_r, new_c)

                    conn.sendall(f"OK MOVE {new_r} {new_c}\n".encode())
                    print(f"[MOVE] mutare valida, pozitie noua ({new_r}, {new_c})")

                broadcast_positions(udp_sock)

                if tile == "E":  # jucătorul a ajuns la ieșire
                    print(f"[MOVE] {player_name} a castigat!")
                    with player_lock:
                        state = player_state.get(player_name)
                        current_level = state["level"] if state else 0

                    if current_level >= len(MAZES) - 1:
                        conn.sendall(f"WIN {player_name}\n".encode())
                    else:
                        next_level = current_level + 1
                        conn.sendall(f"LEVELUP {next_level + 1}\n".encode())
                        start_pos = send_level(conn, next_level)
                        with player_lock:
                            if state:
                                state["level"] = next_level
                                state["pos"] = start_pos
                        broadcast_positions(udp_sock)


            else:
                conn.sendall(f"OK: {message}\n".encode())

    finally:
        print(f"[DISCONNECT] {addr} ({player_name})")  # curatam starea la deconectare
        with player_lock:
            if player_name in player_state:
                del player_state[player_name]
            if udp_port is not None:
                target = (addr[0], udp_port)
                if target in udp_targets:
                    udp_targets.remove(target)
        if conn in clients:
            clients.remove(conn)
        conn.close()


def main():
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)  # socket TCP pentru conexiuni
    server_sock.bind((HOST, PORT))  # legăm la IP + port
    server_sock.listen()  # punem serverul în modul ascultare
    udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)  # socket UDP pentru broadcast
    udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # permitem refolosirea portului

    print(f"[LISTENING] Serverul asculta pe {HOST}:{PORT}")

    while True:
        conn, addr = server_sock.accept()  # blocant: asteptam client nou
        clients.append(conn)  # ținem socketul pentru curatare
        thread = threading.Thread(target=handle_client, args=(conn, addr, udp_sock), daemon=True)  # thread per client
        thread.start() 

if __name__ == "__main__":
    main()  