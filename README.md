# Maze Escape

Simple multiplayer maze game with:
- a TCP/UDP client written in C
- a server written in Python

The client connects to the server over TCP, receives the current maze and move results, and listens on a UDP port for position updates about all connected players.

## Files

- `client.c` - game client
- `server.py` - game server

## What the project does

- The server stores 5 maze levels directly in the source code.
- A client connects to the server on TCP port `6000`.
- After connecting, the client sends:
  - `JOIN <name>`
  - `UDPPORT <port>`
- The server sends back:
  - the current level number
  - the maze dimensions and maze content
  - the start position
- The player moves with `W`, `A`, `S`, `D`.
- For each valid move, the server updates the player position and returns `OK MOVE row col`.
- If the move hits a wall or goes out of bounds, the server returns `INVALID`.
- When a player reaches `E`, the server either loads the next level or sends `WIN`.

## Protocol used in the project

### TCP
TCP is used for:
- joining the game
- sending the UDP listening port
- sending move commands
- receiving the maze
- receiving the start position
- receiving move validation
- receiving level-up / win messages

Client commands:
- `JOIN <name>`
- `UDPPORT <port>`
- `MOVE UP`
- `MOVE DOWN`
- `MOVE LEFT`
- `MOVE RIGHT`

Server messages:
- `WELCOME <name>`
- `LEVEL <number>`
- `MAZE <rows> <cols>`
- `START <row> <col>`
- `OK MOVE <row> <col>`
- `INVALID`
- `LEVELUP <number>`
- `WIN <name>`

### UDP
UDP is used only for player state updates.

The server sends packets in this format:

STATE <count>
<name> <level> <row> <col>
<name> <level> <row> <col>
...

The client reads these packets and keeps a local list of other players.

## How multiplayer is shown

The client prints the maze in the terminal.

- the local player is displayed as `P`
- other players are displayed using the first letter of their name
- only players on the same level are drawn on the current maze

## Concurrency

- The server starts one Python thread per TCP client connection.
- The server protects shared player data with a lock.
- The client starts a separate UDP listener thread so it can receive player updates while the main thread handles TCP messages and keyboard input.

## How to Run

### 1. Start the server

```bash
python3 server.py
```

### 2. Compile the client

```bash
gcc client.c -o client -lpthread
```

### 3. Run one or more clients

```bash
./client
```

Enter a player name when prompted.

## Example Gameplay Flow

1. The client connects to the server over TCP.
2. The player sends a username and UDP listening port.
3. The server sends the current maze and start position.
4. The player moves using `W`, `A`, `S`, `D`.
5. Valid moves are processed by the server.
6. Player positions are broadcast to all clients via UDP.
7. Reaching `E` loads the next level.
8. Completing the final level triggers the win condition.
