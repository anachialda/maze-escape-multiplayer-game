#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <arpa/inet.h>
#include <pthread.h>
#include <sys/socket.h>
#include <time.h>

#define SERVER_IP "127.0.0.1"
#define TCP_PORT 6000
#define BUF_SIZE 1024
#define MAX_ROWS 30
#define MAX_COLS 100

// game state
char maze[MAX_ROWS][MAX_COLS];
int maze_rows = 0;
int maze_cols = 0;
int player_r = 0, player_c = 0;
int current_level = 0;
char my_name[50];

// tinem datele celorlalti jucatori prin UDP
typedef struct {
    char name[50];
    int level;
    int r;
    int c;
} RemotePlayer;

RemotePlayer others[50];
int others_count = 0;

pthread_mutex_t state_lock;

// Helper: citim o singura linie din TCP
int recv_line(int sock, char *buffer, int size) {
    int i = 0;
    char c = '\0';
    while (i < size - 1) {
        int n = recv(sock, &c, 1, 0);
        if (n <= 0) return -1; 
        buffer[i++] = c;
        if (c == '\n') break;
    }
    buffer[i] = '\0';
    return i;
}

// printeaza maze ul
void print_maze() {
    pthread_mutex_lock(&state_lock);
    
    char display[MAX_ROWS][MAX_COLS];
    
    for(int i=0; i<maze_rows; i++) {
        strncpy(display[i], maze[i], MAX_COLS);
        if(strlen(display[i]) > MAX_COLS) display[i][MAX_COLS-1] = 0; 
    }

    // arata si ceilalti jucatori unde se afla pe harta 
    for (int i = 0; i < others_count; i++) {
        if (strcmp(others[i].name, my_name) != 0 && others[i].level == current_level) {
            int r = others[i].r;
            int c = others[i].c;
            if (r >= 0 && r < maze_rows && c >= 0 && c < strlen(display[r])) {
                // se foloseste prima litera din nume
                display[r][c] = others[i].name[0]; 
            }
        }
    }

    // arata pozitia mea cu 'P'
    if (player_r >= 0 && player_r < maze_rows && player_c >= 0 && player_c < strlen(display[player_r])) {
        display[player_r][player_c] = 'P';
    }
    
    pthread_mutex_unlock(&state_lock);

    printf("\n=== LEVEL %d | POS (%d, %d) ===\n", current_level, player_r, player_c);
    for (int i = 0; i < maze_rows; i++) {
        printf("%s", display[i]);
        if (display[i][strlen(display[i])-1] != '\n') printf("\n");
    }
    printf("Move (WASD): ");
    fflush(stdout);
}

// UDP
void *udp_listener_func(void *arg) {
    int udp_port = *((int *)arg);
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    
    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_ANY);
    addr.sin_port = htons(udp_port);

    if (bind(sock, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        perror("[UDP] Bind failed");
        return NULL;
    }

    char buffer[4096];
    while (1) {
        struct sockaddr_in sender;
        socklen_t slen = sizeof(sender);
        int n = recvfrom(sock, buffer, sizeof(buffer) - 1, 0, (struct sockaddr *)&sender, &slen);
        if (n > 0) {
            buffer[n] = '\0';
            
            pthread_mutex_lock(&state_lock);
            others_count = 0;
            
            char *line = strtok(buffer, "\n");
            if (line && strncmp(line, "STATE", 5) == 0) {
                while ((line = strtok(NULL, "\n")) != NULL) {
                    char p_name[50];
                    int p_lvl, p_r, p_c;
                    if (sscanf(line, "%s %d %d %d", p_name, &p_lvl, &p_r, &p_c) == 4) {
                        strcpy(others[others_count].name, p_name);
                        others[others_count].level = p_lvl;
                        others[others_count].r = p_r;
                        others[others_count].c = p_c;
                        others_count++;
                    }
                }
            }
            pthread_mutex_unlock(&state_lock);
        }
    }
    close(sock);
    return NULL;
}

int main() {
    srand(time(NULL));
    pthread_mutex_init(&state_lock, NULL);

    // conexiunea TCP
    int tcp_sock = socket(AF_INET, SOCK_STREAM, 0);
    struct sockaddr_in serv_addr;
    serv_addr.sin_family = AF_INET;
    serv_addr.sin_port = htons(TCP_PORT);
    inet_pton(AF_INET, SERVER_IP, &serv_addr.sin_addr);

    if (connect(tcp_sock, (struct sockaddr *)&serv_addr, sizeof(serv_addr)) < 0) {
        printf("Connection failed\n");
        return -1;
    }

    printf("Connected to server! Enter Name: ");
    scanf("%49s", my_name);

    // port UDP
    int my_udp_port = 10000 + (rand() % 10000);
    pthread_t udp_thread;
    if (pthread_create(&udp_thread, NULL, udp_listener_func, &my_udp_port) != 0) {
        perror("Failed to create UDP thread");
        return 1;
    }

    char msg[128];
    sprintf(msg, "JOIN %s\n", my_name);
    send(tcp_sock, msg, strlen(msg), 0);
    
    sprintf(msg, "UDPPORT %d\n", my_udp_port);
    send(tcp_sock, msg, strlen(msg), 0);

    char buffer[BUF_SIZE];
    
    while (1) {
        
        int ready_for_input = 0;
        
        while (!ready_for_input) {
            if (recv_line(tcp_sock, buffer, BUF_SIZE) <= 0) {
                printf("Server disconnected.\n");
                goto cleanup;
            }

            buffer[strcspn(buffer, "\n")] = 0;

            if (strncmp(buffer, "LEVEL", 5) == 0) {
                sscanf(buffer, "LEVEL %d", &current_level);
            } 
            else if (strncmp(buffer, "MAZE", 4) == 0) {
                sscanf(buffer, "MAZE %d %d", &maze_rows, &maze_cols);
                pthread_mutex_lock(&state_lock);
                for(int i=0; i<maze_rows; i++) {
                    recv_line(tcp_sock, maze[i], MAX_COLS);
                    maze[i][strcspn(maze[i], "\r\n")] = 0;
                }
                pthread_mutex_unlock(&state_lock);
            }
            else if (strncmp(buffer, "START", 5) == 0) {
                sscanf(buffer, "START %d %d", &player_r, &player_c);
                print_maze();
                ready_for_input = 1;
            }
            else if (strncmp(buffer, "OK MOVE", 7) == 0) {
                int r, c;
                sscanf(buffer, "OK MOVE %d %d", &r, &c);
                pthread_mutex_lock(&state_lock);
                player_r = r;
                player_c = c;
                pthread_mutex_unlock(&state_lock);
                print_maze();
                
                //daca ajungem pe E -> level up
                if (maze[player_r][player_c] != 'E') {
                    ready_for_input = 1;
                }
            }
            else if (strncmp(buffer, "INVALID", 7) == 0) {
                printf("Cannot move there (Wall)!\nMove (WASD): ");
                fflush(stdout);
                ready_for_input = 1; 
            }
            else if (strncmp(buffer, "WIN", 3) == 0) {
                printf("\n\n🏆 YOU WON! %s 🏆\n", buffer);
                goto cleanup;
            }
            else if (strncmp(buffer, "LEVELUP", 7) == 0) {
                printf("Level Complete! Loading next...\n");
            }
        }

        
        while (1) {
            char cmd[100];
            scanf("%99s", cmd); 

            char direction[10] = "";
            int valid = 0;

            if (strcasecmp(cmd, "w") == 0) { strcpy(direction, "UP"); valid = 1; }
            else if (strcasecmp(cmd, "s") == 0) { strcpy(direction, "DOWN"); valid = 1; }
            else if (strcasecmp(cmd, "a") == 0) { strcpy(direction, "LEFT"); valid = 1; }
            else if (strcasecmp(cmd, "d") == 0) { strcpy(direction, "RIGHT"); valid = 1; }
            else if (strcasecmp(cmd, "exit") == 0) { goto cleanup; }
            
            if (valid) {
                sprintf(msg, "MOVE %s\n", direction);
                send(tcp_sock, msg, strlen(msg), 0);
                break;
            } else {
                printf("[ERROR] Key '%s' not supported.\nTry again (WASD): ", cmd);
                fflush(stdout);
            }
        }
    }

cleanup:
    close(tcp_sock);
    return 0;
}
