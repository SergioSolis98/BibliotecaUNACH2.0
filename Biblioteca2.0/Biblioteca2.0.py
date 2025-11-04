import mysql.connector
import hashlib
import datetime
import customtkinter as ctk
import serial
import time
from serial.tools import list_ports
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
import csv
import json
import os
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import seaborn as sns
import subprocess
import tempfile

# -----------------------------
# Configuracion visual mejorada
# -----------------------------
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

# Colores personalizados
COLOR_PRIMARY = "#2E86AB"
COLOR_SECONDARY = "#A23B72"
COLOR_SUCCESS = "#27AE60"
COLOR_WARNING = "#F39C12"
COLOR_DANGER = "#E74C3C"
COLOR_DARK = "#2C3E50"
COLOR_LIGHT = "#ECF0F1"

# Configuracion de permisos
PERMISSIONS = {
    'Estudiante': ['prestar_libros', 'devolver_libros', 'ver_historial', 'ver_recomendaciones'],
    'Bibliotecario': ['prestar_libros', 'devolver_libros', 'ver_historial', 'ver_recomendaciones', 
                     'registrar_libros', 'registrar_usuarios', 'exportar_reportes'],
    'Administrador': ['prestar_libros', 'devolver_libros', 'ver_historial', 'ver_recomendaciones',
                     'registrar_libros', 'registrar_usuarios', 'registrar_maestros', 
                     'asignar_libros_maestros', 'exportar_reportes', 'backup_restore', 
                     'ver_estadisticas', 'gestionar_usuarios']
}

def listar_puertos_disponibles():
    return [p.device for p in list_ports.comports()]

def abrir_serial(puerto=None, baud=9600, timeout=2):
    """Intenta abrir el puerto serial; si puerto es None, lista y prueba el primero."""
    try:
        if puerto is None:
            puertos = listar_puertos_disponibles()
            if not puertos:
                print("No se encontraron puertos serial disponibles.")
                return None
            puerto = puertos[0]  # toma el primero por defecto
            print(f"Intentando abrir puerto por defecto: {puerto}")
        ser = serial.Serial(puerto, baud, timeout=timeout)
        # opcional: limpiar buffer
        time.sleep(0.1)
        ser.reset_input_buffer()
        return ser
    except Exception as e:
        print(f"No se pudo inicializar el lector RFID en {puerto}: {e}")
        return None

# Variable global para conexión serial
ser = None

def verificar_conexion_rfid():
    """Verifica y establece conexión con el lector RFID"""
    global ser
    if not ser:
        puertos = listar_puertos_disponibles()
        print(f"Puertos disponibles: {puertos}")
        ser = abrir_serial(None, 9600)
        if ser:
            print(f"Conectado a: {ser.port}")
        else:
            print("No se pudo conectar al lector RFID")
    return ser is not None

def leer_tarjeta_rfid():
    global ser
    if not ser:
        return None
    try:
        if ser.in_waiting > 0:
            # Leer todos los datos disponibles
            raw_data = ser.read(ser.in_waiting)
            print(f"Datos RAW recibidos: {raw_data}")
            print(f"Hex: {raw_data.hex()}")
            
            # Decodificar como texto
            try:
                tag_text = raw_data.decode('utf-8', errors='ignore').strip()
                print(f"Como texto: '{tag_text}'")
            except:
                tag_text = ""
            
            # Buscar el UID en el formato "Card UID: XX XX XX XX"
            if "Card UID:" in tag_text:
                import re
                # Buscar patrones de UID (ej: "56 CF 94 9F")
                uid_match = re.search(r'Card UID:\s*([0-9A-Fa-f\s]+)', tag_text)
                if uid_match:
                    uid_with_spaces = uid_match.group(1).strip()
                    # Remover espacios y convertir a mayúsculas
                    uid = uid_with_spaces.replace(" ", "").upper()
                    print(f"UID extraído: {uid}")
                    return uid
            
            # Si no se encuentra en ese formato, buscar cualquier patrón hexadecimal de 8 caracteres
            import re
            hex_pattern = re.search(r'[0-9A-Fa-f]{8,}', tag_text)
            if hex_pattern:
                uid = hex_pattern.group(0).upper()
                print(f"UID encontrado por patrón: {uid}")
                return uid
            
            print("No se pudo extraer UID válido")
            return None
            
    except Exception as e:
        print(f"Error leyendo RFID: {e}")
    return None
def limpiar_buffer_rfid():
    """Limpia el buffer del lector RFID antes de una nueva lectura"""
    global ser
    if ser and ser.in_waiting > 0:
        try:
            # Leer y descartar datos antiguos
            ser.read(ser.in_waiting)
            print("Buffer limpiado")
        except Exception as e:
            print(f"Error limpiando buffer: {e}")

# Modificar la función login_con_tarjeta para usar limpieza:
def login_con_tarjeta(self):
    """Permite el acceso usando tarjeta RFID"""
    global ser
    
    # Verificar conexión
    if not verificar_conexion_rfid():
        messagebox.showerror("Error", "Lector RFID no detectado o no pudo abrirse el puerto.")
        return

    # LIMPIAR BUFFER ANTES DE LEER
    limpiar_buffer_rfid()
    
    messagebox.showinfo("Lectura RFID", "Pase su tarjeta por el lector...")
    
    tag = None
    for _ in range(50):  # espera ~10 segundos
        tag = leer_tarjeta_rfid()
        if tag:
            print(f"Tag final: {tag}")
            break
        self.update()
        time.sleep(0.2)

    if not tag:
        messagebox.showwarning("Sin lectura", "No se detectó ninguna tarjeta RFID.")
        return

    user = login_rfid(tag)
    if user:
        self.current_user = user
        self.lbl_user.configure(text=f"{user[1]}\n({user[2]})", text_color=COLOR_SUCCESS)
        self.btn_login.configure(text="Cerrar sesion", command=self.logout)
        messagebox.showinfo("Bienvenido", f"Acceso concedido: {user[1]} ({user[2]})")
        self._build_dashboard()
    else:
        messagebox.showerror("Error", f"Tag '{tag}' no encontrado en la base de datos.")
def verificar_tags_registrados():
    """Función para verificar qué tags hay en la base de datos"""
    conn = get_connection()
    if not conn:
        return
    
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id_usuario, nombre, tipo, rfid_tag FROM Usuario WHERE rfid_tag IS NOT NULL")
        usuarios_con_tag = cursor.fetchall()
        
        print("=== USUARIOS CON TAGS RFID REGISTRADOS ===")
        for usuario in usuarios_con_tag:
            print(f"ID: {usuario[0]}, Nombre: {usuario[1]}, Tipo: {usuario[2]}, Tag: {usuario[3]}")
        
        if not usuarios_con_tag:
            print("No hay usuarios con tags RFID registrados")
            
    except Exception as e:
        print(f"Error al verificar tags: {e}")
    finally:
        cursor.close()
        conn.close()

def asignar_tag_a_usuario(id_usuario, tag_rfid):
    """Asigna un tag RFID a un usuario existente"""
    conn = get_connection()
    if not conn:
        return False
    
    try:
        cursor = conn.cursor()
        
        # Verificar si el tag ya está en uso
        cursor.execute("SELECT id_usuario FROM Usuario WHERE rfid_tag=%s AND id_usuario != %s", (tag_rfid, id_usuario))
        if cursor.fetchone():
            messagebox.showerror("Error", "Este tag RFID ya está asignado a otro usuario")
            return False
        
        # Actualizar el usuario con el tag
        cursor.execute("UPDATE Usuario SET rfid_tag=%s WHERE id_usuario=%s", (tag_rfid, id_usuario))
        conn.commit()
        
        messagebox.showinfo("Éxito", "Tag RFID asignado correctamente al usuario")
        return True
        
    except Exception as e:
        messagebox.showerror("Error", f"No se pudo asignar el tag: {e}")
        return False
    finally:
        cursor.close()
        conn.close()

# -----------------------------
# Clase para dialogs con scroll
# -----------------------------
class ScrollableDialog(ctk.CTkToplevel):
    def __init__(self, parent, title, width=600, height=500):
        super().__init__(parent)
        self.title(title)
        self.geometry(f"{width}x{height}")
        self.resizable(True, True)
        self.transient(parent)
        self.grab_set()
        
        # Configurar grid principal
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        
        # Crear frame principal con scrollbar
        self.main_frame = ctk.CTkFrame(self)
        self.main_frame.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        self.main_frame.grid_columnconfigure(0, weight=1)
        self.main_frame.grid_rowconfigure(0, weight=1)
        
        # Crear canvas y scrollbar
        self.canvas = tk.Canvas(self.main_frame, bg="#2b2b2b", highlightthickness=0)
        self.scrollbar = ctk.CTkScrollbar(self.main_frame, orientation="vertical", command=self.canvas.yview)
        self.scrollable_frame = ctk.CTkFrame(self.canvas)
        
        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )
        
        self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar.grid(row=0, column=1, sticky="ns")
        
        self.main_frame.grid_rowconfigure(0, weight=1)
        self.main_frame.grid_columnconfigure(0, weight=1)
        
        # Bind mouse wheel
        self.canvas.bind("<MouseWheel>", self._on_mousewheel)
        self.scrollable_frame.bind("<MouseWheel>", self._on_mousewheel)
    
    def _on_mousewheel(self, event):
        self.canvas.yview_scroll(int(-1*(event.delta/120)), "units")

# -----------------------------
# Utilidades de BD y seguridad
# -----------------------------
DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "",
    "database": "libreria",
    "port": 3306
}

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def get_connection():
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        return conn
    except mysql.connector.Error as err:
        messagebox.showerror("Error de conexion", f"No se pudo conectar a la BD:\n{err}")
        return None

def check_permission(user_type, permission):
    return user_type in PERMISSIONS and permission in PERMISSIONS[user_type]

# -----------------------------
# Funciones de Exportacion
# -----------------------------
def exportar_csv(datos, nombre_archivo, headers=None):
    try:
        with open(nombre_archivo, 'w', newline='', encoding='utf-8') as archivo:
            writer = csv.writer(archivo)
            if headers:
                writer.writerow(headers)
            writer.writerows(datos)
        return True
    except Exception as e:
        messagebox.showerror("Error", f"No se pudo exportar CSV: {e}")
        return False

def exportar_json(datos, nombre_archivo):
    try:
        with open(nombre_archivo, 'w', encoding='utf-8') as archivo:
            json.dump(datos, archivo, ensure_ascii=False, indent=2, default=str)
        return True
    except Exception as e:
        messagebox.showerror("Error", f"No se pudo exportar JSON: {e}")
        return False

# -----------------------------
# Funciones principales (BD) 
# -----------------------------
def registrar_maestro_db(nombre, materia, current_user=None):
    if current_user and not check_permission(current_user[2], 'registrar_maestros'):
        messagebox.showerror("Permiso denegado", "Solo administradores pueden registrar maestros")
        return False
        
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO Maestro (nombre, materia) VALUES (%s, %s)", (nombre, materia))
        conn.commit()
        messagebox.showinfo("Exito", "Maestro registrado correctamente.")
        return True
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudo registrar maestro:\n{e}")
        return False
    finally:
        cursor.close()
        conn.close()

def asignar_libro_a_maestro_db(id_maestro, id_libro, current_user=None):
    if current_user and not check_permission(current_user[2], 'asignar_libros_maestros'):
        messagebox.showerror("Permiso denegado", "Solo administradores pueden asignar libros a maestros")
        return False
        
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        cursor.execute("INSERT IGNORE INTO Maestro_Libro (id_maestro, id_libro) VALUES (%s, %s)", (id_maestro, id_libro))
        conn.commit()
        messagebox.showinfo("Exito", "Libro asignado correctamente al maestro.")
        return True
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudo asignar libro:\n{e}")
        return False
    finally:
        cursor.close()
        conn.close()

def registrar_usuario_db(nombre, correo, tipo, password, current_user=None):
    if current_user and not check_permission(current_user[2], 'registrar_usuarios'):
        messagebox.showerror("Permiso denegado", "Solo bibliotecarios y administradores pueden registrar usuarios")
        return False
        
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        
        # Verificar si el correo ya existe
        cursor.execute("SELECT id_usuario FROM Usuario WHERE correo=%s", (correo,))
        if cursor.fetchone():
            messagebox.showerror("Error", "Este correo ya esta registrado")
            return False
        
        cursor.execute("""
            INSERT INTO Usuario (nombre, correo, tipo, fecha_registro, password_hash)
            VALUES (%s, %s, %s, CURDATE(), %s)
        """, (nombre, correo, tipo, hash_password(password)))
        conn.commit()
        messagebox.showinfo("Exito", "Usuario registrado correctamente.")
        return True
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudo registrar usuario:\n{e}")
        return False
    finally:
        cursor.close()
        conn.close()

# FUNCION LOGIN
def login_db(correo, password):
    conn = get_connection()
    if not conn:
        return None
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id_usuario, nombre, tipo, password_hash FROM Usuario WHERE correo=%s", (correo,))
        user = cursor.fetchone()
        
        if user:
            # VERIFICAR CONTRASENA correctamente
            password_hash = hash_password(password)
            if user[3] == password_hash:
                return user  # Login exitoso
            else:
                messagebox.showerror("Error", "Contrasena incorrecta")
                return None
        else:
            messagebox.showerror("Error", "Usuario no encontrado")
            return None
            
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"Error en login:\n{e}")
        return None
    finally:
        cursor.close()
        conn.close()

def login_rfid(tag_id):
    conn = get_connection()
    if not conn:
        return None
    try:
        cursor = conn.cursor()
        cursor.execute('SELECT id_usuario, nombre, tipo FROM Usuario WHERE rfid_tag=%s', (tag_id,))
        user = cursor.fetchone()
        if user:
            # Permitir acceso a todos los tipos de usuarios, no solo administradores
            return user
        else:
            messagebox.showerror('Error', 'Tarjeta no registrada en el sistema.')
            return None
    except Exception as e:
        messagebox.showerror('Error', f'No se pudo verificar la tarjeta RFID:\n{e}')
        return None
    finally:
        cursor.close()
        conn.close()

# FUNCION REGISTRO PUBLICO 
def registrar_usuario_publico(nombre, correo, tipo, password):
    """Registro publico para nuevos usuarios"""
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        
        # Verificar si el correo ya existe
        cursor.execute("SELECT id_usuario FROM Usuario WHERE correo=%s", (correo,))
        if cursor.fetchone():
            messagebox.showerror("Error", "Este correo ya esta registrado")
            return False
        
        # Registrar nuevo usuario
        cursor.execute("""
            INSERT INTO Usuario (nombre, correo, tipo, fecha_registro, password_hash)
            VALUES (%s, %s, %s, CURDATE(), %s)
        """, (nombre, correo, tipo, hash_password(password)))
        conn.commit()
        messagebox.showinfo("Exito", "Usuario registrado correctamente. Ya puede iniciar sesion.")
        return True
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudo registrar usuario:\n{e}")
        return False
    finally:
        cursor.close()
        conn.close()

# FUNCION CAMBIAR CONTRASENA 
def cambiar_password_db(id_usuario, password_actual, nueva_password):
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        
        # Verificar contrasena actual
        cursor.execute("SELECT password_hash FROM Usuario WHERE id_usuario=%s", (id_usuario,))
        resultado = cursor.fetchone()
        
        if not resultado or resultado[0] != hash_password(password_actual):
            messagebox.showerror("Error", "Contrasena actual incorrecta")
            return False
        
        # Actualizar contrasena
        cursor.execute("UPDATE Usuario SET password_hash=%s WHERE id_usuario=%s", 
                      (hash_password(nueva_password), id_usuario))
        conn.commit()
        messagebox.showinfo("Exito", "Contrasena actualizada correctamente")
        return True
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudo cambiar la contrasena:\n{e}")
        return False
    finally:
        cursor.close()
        conn.close()

def registrar_libro_db(titulo, anio, genero, autor_nombre, nacionalidad, current_user=None):
    if current_user and not check_permission(current_user[2], 'registrar_libros'):
        messagebox.showerror("Permiso denegado", "Solo bibliotecarios y administradores pueden registrar libros")
        return False
        
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        # Verificar si el autor ya existe
        cursor.execute("SELECT id_autor FROM Autor WHERE nombre=%s", (autor_nombre,))
        autor = cursor.fetchone()
        
        if not autor:
            # Insertar nuevo autor
            cursor.execute("INSERT INTO Autor (nombre, nacionalidad) VALUES (%s, %s)", (autor_nombre, nacionalidad))
            conn.commit()
            autor_id = cursor.lastrowid
        else:
            autor_id = autor[0]

        # Insertar libro
        cursor.execute("INSERT INTO Libro (titulo, anio_publicacion, genero, disponible) VALUES (%s, %s, %s, TRUE)",
                       (titulo, anio if anio else None, genero))
        conn.commit()
        libro_id = cursor.lastrowid

        # Relacion libro-autor
        cursor.execute("INSERT IGNORE INTO Libro_Autor (id_libro, id_autor) VALUES (%s, %s)", (libro_id, autor_id))
        conn.commit()
        messagebox.showinfo("Exito", f"Libro '{titulo}' registrado correctamente.")
        return True
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudo registrar libro:\n{e}")
        return False
    finally:
        cursor.close()
        conn.close()

def listar_libros_db(filtro_title=None, filtro_genero=None):
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor()
        query = "SELECT id_libro, titulo, anio_publicacion, genero, disponible FROM Libro"
        conds = []
        params = []
        if filtro_title:
            conds.append("titulo LIKE %s")
            params.append(f"%{filtro_title}%")
        if filtro_genero:
            conds.append("genero LIKE %s")
            params.append(f"%{filtro_genero}%")
        if conds:
            query += " WHERE " + " AND ".join(conds)
        query += " ORDER BY titulo"
        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()
        return rows
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudieron obtener libros:\n{e}")
        return []
    finally:
        cursor.close()
        conn.close()

def prestar_libro_db(id_usuario, id_libro, current_user=None):
    if current_user and not check_permission(current_user[2], 'prestar_libros'):
        messagebox.showerror("Permiso denegado", "No tiene permisos para prestar libros")
        return False
        
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        # verificar disponibilidad
        cursor.execute("SELECT disponible FROM Libro WHERE id_libro=%s", (id_libro,))
        fila = cursor.fetchone()
        if not fila:
            messagebox.showwarning("Aviso", "Libro no existe.")
            return False
        if not fila[0]:
            messagebox.showwarning("No disponible", "El libro ya esta prestado.")
            return False

        fecha_prestamo = datetime.now().date()
        fecha_limite = fecha_prestamo + timedelta(days=21)
        
        cursor.execute("INSERT INTO Prestamo (id_usuario, id_libro, fecha_prestamo, fecha_limite) VALUES (%s, %s, %s, %s)", 
                      (id_usuario, id_libro, fecha_prestamo, fecha_limite))
        cursor.execute("UPDATE Libro SET disponible=FALSE WHERE id_libro=%s", (id_libro,))
        cursor.execute("INSERT INTO Historial (id_usuario, id_libro, accion, fecha) VALUES (%s,%s,'Prestamo',NOW())", (id_usuario, id_libro))
        conn.commit()
        messagebox.showinfo("Exito", f"Prestamo registrado correctamente. Fecha limite: {fecha_limite}")
        return True
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudo prestar el libro:\n{e}")
        return False
    finally:
        cursor.close()
        conn.close()

def devolver_libro_db(id_usuario, id_libro, current_user=None):
    if current_user and not check_permission(current_user[2], 'devolver_libros'):
        messagebox.showerror("Permiso denegado", "No tiene permisos para devolver libros")
        return False
        
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        cursor.execute("""UPDATE Prestamo
                          SET fecha_devolucion = CURDATE()
                          WHERE id_usuario=%s AND id_libro=%s AND fecha_devolucion IS NULL""",
                       (id_usuario, id_libro))
        cursor.execute("UPDATE Libro SET disponible=TRUE WHERE id_libro=%s", (id_libro,))
        cursor.execute("INSERT INTO Historial (id_usuario, id_libro, accion, fecha) VALUES (%s,%s,'Devolucion',NOW())", (id_usuario, id_libro))
        conn.commit()
        messagebox.showinfo("Exito", "Devolucion registrada correctamente.")
        return True
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudo devolver el libro:\n{e}")
        return False
    finally:
        cursor.close()
        conn.close()

def obtener_prestamos_vencidos():
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT p.id_prestamo, u.nombre, l.titulo, p.fecha_prestamo, p.fecha_limite
            FROM Prestamo p
            JOIN Usuario u ON p.id_usuario = u.id_usuario
            JOIN Libro l ON p.id_libro = l.id_libro
            WHERE p.fecha_devolucion IS NULL AND p.fecha_limite < CURDATE()
        """)
        return cursor.fetchall()
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudieron obtener prestamos vencidos:\n{e}")
        return []
    finally:
        cursor.close()
        conn.close()

def obtener_estadisticas_generales():
    conn = get_connection()
    if not conn:
        return {}
    try:
        cursor = conn.cursor()
        stats = {}
        
        # Total libros
        cursor.execute("SELECT COUNT(*) FROM Libro")
        stats['total_libros'] = cursor.fetchone()[0]
        
        # Libros disponibles
        cursor.execute("SELECT COUNT(*) FROM Libro WHERE disponible = TRUE")
        stats['libros_disponibles'] = cursor.fetchone()[0]
        
        # Total usuarios
        cursor.execute("SELECT COUNT(*) FROM Usuario")
        stats['total_usuarios'] = cursor.fetchone()[0]
        
        # Prestamos activos
        cursor.execute("SELECT COUNT(*) FROM Prestamo WHERE fecha_devolucion IS NULL")
        stats['prestamos_activos'] = cursor.fetchone()[0]
        
        # Prestamos vencidos
        cursor.execute("SELECT COUNT(*) FROM Prestamo WHERE fecha_devolucion IS NULL AND fecha_limite < CURDATE()")
        stats['prestamos_vencidos'] = cursor.fetchone()[0]
        
        return stats
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudieron obtener estadisticas:\n{e}")
        return {}
    finally:
        cursor.close()
        conn.close()

def obtener_top_libros(limit=5):
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT l.titulo, COUNT(p.id_libro) as total_prestamos
            FROM Prestamo p
            JOIN Libro l ON p.id_libro = l.id_libro
            GROUP BY p.id_libro, l.titulo
            ORDER BY total_prestamos DESC
            LIMIT %s
        """, (limit,))
        return cursor.fetchall()
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudieron obtener top libros:\n{e}")
        return []
    finally:
        cursor.close()
        conn.close()

def obtener_prestamos_por_genero():
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT l.genero, COUNT(p.id_prestamo) as total
            FROM Prestamo p
            JOIN Libro l ON p.id_libro = l.id_libro
            GROUP BY l.genero
            ORDER BY total DESC
        """)
        return cursor.fetchall()
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudieron obtener prestamos por genero:\n{e}")
        return []
    finally:
        cursor.close()
        conn.close()

def obtener_actividad_semanal():
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT DATE(fecha_prestamo) as dia, COUNT(*) as total
            FROM Prestamo
            WHERE fecha_prestamo >= DATE_SUB(CURDATE(), INTERVAL 7 DAY)
            GROUP BY DATE(fecha_prestamo)
            ORDER BY dia
        """)
        return cursor.fetchall()
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudieron obtener actividad semanal:\n{e}")
        return []
    finally:
        cursor.close()
        conn.close()

def obtener_libros_mas_leidos_db(limit=10):
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT l.titulo, COUNT(p.id_libro) AS total_prestamos
            FROM Prestamo p
            JOIN Libro l ON p.id_libro = l.id_libro
            GROUP BY p.id_libro, l.titulo
            ORDER BY total_prestamos DESC
            LIMIT %s
        """, (limit,))
        return cursor.fetchall()
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudieron obtener libros mas leidos:\n{e}")
        return []
    finally:
        cursor.close()
        conn.close()

def obtener_historial_usuario_db(id_usuario, limit=100):
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT l.titulo, h.accion, h.fecha
            FROM Historial h
            JOIN Libro l ON h.id_libro = l.id_libro
            WHERE h.id_usuario = %s
            ORDER BY h.fecha DESC
            LIMIT %s
        """, (id_usuario, limit))
        return cursor.fetchall()
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudieron obtener historial:\n{e}")
        return []
    finally:
        cursor.close()
        conn.close()

def recomendar_por_genero_db(id_usuario, limit=5):
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT l.genero, COUNT(*) as total
            FROM Prestamo p
            JOIN Libro l ON p.id_libro = l.id_libro
            WHERE p.id_usuario = %s
            GROUP BY l.genero
            ORDER BY total DESC
            LIMIT 1
        """, (id_usuario,))
        pref = cursor.fetchone()
        if not pref:
            return []
        genero = pref[0]
        cursor.execute("SELECT id_libro, titulo FROM Libro WHERE genero=%s AND disponible=TRUE LIMIT %s", (genero, limit))
        return cursor.fetchall()
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudieron obtener recomendaciones:\n{e}")
        return []
    finally:
        cursor.close()
        conn.close()
       
def obtener_maestros_db():
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id_maestro, nombre, materia FROM Maestro ORDER BY nombre")
        return cursor.fetchall()
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudieron obtener maestros:\n{e}")
        return []
    finally:
        cursor.close()
        conn.close()

def obtener_libros_por_maestro_db(id_maestro):
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT l.titulo, l.genero, l.anio_publicacion
            FROM Libro l
            JOIN Maestro_Libro ml ON l.id_libro = ml.id_libro
            WHERE ml.id_maestro = %s
        """, (id_maestro,))
        return cursor.fetchall()
    except mysql.connector.Error as e:
        messagebox.showerror("Error", f"No se pudieron obtener los libros del maestro:\n{e}")
        return []
    finally:
        cursor.close()
        conn.close()

# -----------------------------
# Funciones de Backup/Restore
# -----------------------------
def backup_database():
    try:
        # Crear nombre de archivo con fecha
        fecha = datetime.now().strftime("%Y%m%d_%H%M%S")
        nombre_backup = f"backup_libreria_{fecha}.sql"
        
        # Comando mysqldump
        comando = [
            "mysqldump",
            f"--host={DB_CONFIG['host']}",
            f"--user={DB_CONFIG['user']}",
            f"--password={DB_CONFIG['password']}",
            DB_CONFIG['database']
        ]
        
        # Ejecutar backup
        with open(nombre_backup, 'w', encoding='utf-8') as archivo:
            subprocess.run(comando, stdout=archivo, check=True)
        
        messagebox.showinfo("Backup Exitoso", f"Backup creado: {nombre_backup}")
        return True
        
    except subprocess.CalledProcessError as e:
        messagebox.showerror("Error Backup", f"Error al crear backup: {e}")
        return False
    except Exception as e:
        messagebox.showerror("Error", f"Error inesperado: {e}")
        return False

def restore_database(archivo_sql):
    try:
        # Comando mysql para restaurar
        comando = [
            "mysql",
            f"--host={DB_CONFIG['host']}",
            f"--user={DB_CONFIG['user']}",
            f"--password={DB_CONFIG['password']}",
            DB_CONFIG['database']
        ]
        
        # Ejecutar restauracion
        with open(archivo_sql, 'r', encoding='utf-8') as archivo:
            subprocess.run(comando, stdin=archivo, check=True)
        
        messagebox.showinfo("Restauracion Exitosa", "Base de datos restaurada correctamente")
        return True
        
    except subprocess.CalledProcessError as e:
        messagebox.showerror("Error Restauracion", f"Error al restaurar backup: {e}")
        return False
    except Exception as e:
        messagebox.showerror("Error", f"Error inesperado: {e}")
        return False

# -----------------------------
# Interfaz mejorada - COMPLETA CON CORRECCIONES
# -----------------------------
class BibliotecaApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Sistema de Biblioteca inteligente UNACH - Gestion Integral")
        self.geometry("1400x800")
        self.minsize(1200, 700)
        self.current_user = None

        # Configurar grid principal
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Frames principales
        self.sidebar = ctk.CTkFrame(self, width=280, fg_color=COLOR_DARK, corner_radius=12)
        self.sidebar.grid(row=0, column=0, sticky="nsew", padx=12, pady=12)

        self.main_frame = ctk.CTkFrame(self, fg_color="#1a1a1a", corner_radius=12)
        self.main_frame.grid(row=0, column=1, sticky="nsew", padx=(0, 12), pady=12)

        self._build_sidebar()
        self._build_dashboard()
        # --- BOTON GLOBAL DE REGISTRO EN PANTALLA PRINCIPAL ---
        try:
            btn_registro_global = ctk.CTkButton(
                self.main_frame,
                text="Registrar Nuevo Usuario",
                command=self.open_selector_registro,
                fg_color=COLOR_SECONDARY,
                hover_color="#7D2A5C",
                height=45,
                font=ctk.CTkFont(size=14, weight="bold")
            )
            btn_registro_global.pack(pady=(10, 20))
        except Exception:
            pass

        # Verificar tags al inicio para debug
        verificar_tags_registrados()

    def _build_sidebar(self):
        # Header del sidebar
        header_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        header_frame.pack(fill="x", padx=15, pady=(15, 10))
        
        ctk.CTkLabel(header_frame, text="BIBLIOTECA UNACH", 
                    font=ctk.CTkFont(size=22, weight="bold"), 
                    text_color=COLOR_LIGHT).pack(pady=(0, 5))
        
        ctk.CTkLabel(header_frame, text="Sistema de Gestion", 
                    font=ctk.CTkFont(size=14), 
                    text_color=COLOR_LIGHT).pack()

        # Separador
        ctk.CTkFrame(self.sidebar, height=2, fg_color=COLOR_PRIMARY).pack(fill="x", padx=15, pady=10)

        # Botones del menu
        menu_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        menu_frame.pack(fill="both", expand=True, padx=10, pady=5)

        # Navegacion principal
        ctk.CTkLabel(menu_frame, text="NAVEGACION", 
                    font=ctk.CTkFont(size=14, weight="bold"),
                    text_color=COLOR_PRIMARY).pack(anchor="w", pady=(10, 5))
        
        ctk.CTkButton(menu_frame, 
                     text="Dashboard", 
                     command=self._build_dashboard,
                     fg_color=COLOR_PRIMARY,
                     hover_color="#1F618D",
                     height=35).pack(fill="x", pady=4)
        
        ctk.CTkButton(menu_frame, 
                     text="Catalogo", 
                     command=self._build_main_home,
                     height=35).pack(fill="x", pady=4)

        # Gestion de Usuarios
        ctk.CTkLabel(menu_frame, text="GESTION USUARIOS", 
                    font=ctk.CTkFont(size=14, weight="bold"),
                    text_color=COLOR_PRIMARY).pack(anchor="w", pady=(20, 5))
        
        self.btn_login = ctk.CTkButton(menu_frame, 
                                     text="Iniciar sesion", 
                                     command=self.open_login,
                                     fg_color=COLOR_PRIMARY,
                                     hover_color="#1F618D",
                                     height=35)
        self.btn_login.pack(fill="x", pady=4)
        
        ctk.CTkButton(menu_frame, 
                     text="Registrarse", 
                     command=self.open_registro_publico,
                     fg_color=COLOR_SECONDARY,
                     hover_color="#7D2A5C",
                     height=35).pack(fill="x", pady=4)
        
        ctk.CTkButton(menu_frame, 
                     text="Registrar usuario (admin)", 
                     command=self.open_registrar_usuario,
                     height=35).pack(fill="x", pady=4)
        
        ctk.CTkButton(menu_frame, 
                     text="Cambiar contrasena", 
                     command=self.open_cambiar_password,
                     height=35).pack(fill="x", pady=4)

        # Gestion de Libros
        ctk.CTkLabel(menu_frame, text="GESTION LIBROS", 
                    font=ctk.CTkFont(size=14, weight="bold"),
                    text_color=COLOR_PRIMARY).pack(anchor="w", pady=(20, 5))
        
        ctk.CTkButton(menu_frame, 
                     text="Registrar libro", 
                     command=self.open_registrar_libro,
                     height=35).pack(fill="x", pady=4)

        # Gestion de Maestros
        ctk.CTkLabel(menu_frame, text="GESTION MAESTROS", 
                    font=ctk.CTkFont(size=14, weight="bold"),
                    text_color=COLOR_PRIMARY).pack(anchor="w", pady=(20, 5))
        
        ctk.CTkButton(menu_frame, 
                     text="Registrar maestro", 
                     command=self.open_registrar_maestro,
                     height=35).pack(fill="x", pady=4)
        
        ctk.CTkButton(menu_frame, 
                     text="Asignar libro", 
                     command=self.open_asignar_libro_maestro,
                     height=35).pack(fill="x", pady=4)
        
        ctk.CTkButton(menu_frame, 
                     text="Libros por maestro", 
                     command=self.open_libros_por_maestro,
                     height=35).pack(fill="x", pady=4)

        # Reportes y Analisis
        ctk.CTkLabel(menu_frame, text="REPORTES", 
                    font=ctk.CTkFont(size=14, weight="bold"),
                    text_color=COLOR_PRIMARY).pack(anchor="w", pady=(20, 5))
        
        ctk.CTkButton(menu_frame, 
                     text="Libros mas leidos", 
                     command=self.show_libros_mas_leidos,
                     height=35).pack(fill="x", pady=4)
        
        ctk.CTkButton(menu_frame, 
                     text="Recomendaciones", 
                     command=self.show_recomendaciones_popup,
                     height=35).pack(fill="x", pady=4)
        
        ctk.CTkButton(menu_frame, 
                     text="Exportar reportes", 
                     command=self.open_exportar_reportes,
                     height=35).pack(fill="x", pady=4)

        # Administracion
        ctk.CTkLabel(menu_frame, text="ADMINISTRACION", 
                    font=ctk.CTkFont(size=14, weight="bold"),
                    text_color=COLOR_PRIMARY).pack(anchor="w", pady=(20, 5))
        
        ctk.CTkButton(menu_frame, 
                     text="Backup/Restore", 
                     command=self.open_backup_restore,
                     height=35).pack(fill="x", pady=4)
        
        ctk.CTkButton(menu_frame, 
                     text="Prestamos vencidos", 
                     command=self.show_prestamos_vencidos,
                     height=35).pack(fill="x", pady=4)
        
        # Nueva opción para gestionar tags RFID
        ctk.CTkButton(menu_frame, 
                     text="Gestionar Tags RFID", 
                     command=self.open_gestionar_tags,
                     height=35).pack(fill="x", pady=4)

        # Info de usuario
        user_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        user_frame.pack(side="bottom", fill="x", padx=15, pady=15)
        
        ctk.CTkFrame(user_frame, height=2, fg_color=COLOR_PRIMARY).pack(fill="x", pady=(0, 10))
        
        self.lbl_user = ctk.CTkLabel(user_frame, 
                                   text="No has iniciado sesion", 
                                   wraplength=220,
                                   font=ctk.CTkFont(size=12),
                                   text_color=COLOR_WARNING)
        self.lbl_user.pack()

    def _clear_main(self):
        for w in self.main_frame.winfo_children():
            w.destroy()

    def _build_dashboard(self):
        self._clear_main()
        
        # Header principal
        header_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header_frame.pack(fill="x", padx=20, pady=(15, 10))
        
        ctk.CTkLabel(header_frame, 
                    text="DASHBOARD PRINCIPAL", 
                    font=ctk.CTkFont(size=24, weight="bold"),
                    text_color=COLOR_LIGHT).pack(side="left")
        
        # Estadisticas rapidas
        stats = obtener_estadisticas_generales()
        stats_frame = ctk.CTkFrame(header_frame, fg_color=COLOR_DARK, corner_radius=8)
        stats_frame.pack(side="right", padx=(0, 10))
        
        stats_text = f" {stats.get('total_libros', 0)} Libros |  {stats.get('total_usuarios', 0)} Usuarios"
        ctk.CTkLabel(stats_frame, text=stats_text, 
                    font=ctk.CTkFont(size=12),
                    text_color=COLOR_LIGHT).pack(padx=10, pady=5)

        # Tarjetas de metricas
        metrics_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        metrics_frame.pack(fill="x", padx=20, pady=10)
        
        # Crear tarjetas de metricas
        metrics = [
            ("Libros Disponibles", stats.get('libros_disponibles', 0), COLOR_SUCCESS),
            ("Prestamos Activos", stats.get('prestamos_activos', 0), COLOR_PRIMARY),
            ("Prestamos Vencidos", stats.get('prestamos_vencidos', 0), COLOR_DANGER),
            ("Total Usuarios", stats.get('total_usuarios', 0), COLOR_SECONDARY)
        ]
        
        for i, (title, value, color) in enumerate(metrics):
            card = ctk.CTkFrame(metrics_frame, fg_color=color, corner_radius=10)
            card.grid(row=0, column=i, padx=5, pady=5, sticky="nsew")
            metrics_frame.columnconfigure(i, weight=1)
            
            ctk.CTkLabel(card, text=title, font=ctk.CTkFont(size=12), text_color=COLOR_LIGHT).pack(pady=(10, 5))
            ctk.CTkLabel(card, text=str(value), font=ctk.CTkFont(size=24, weight="bold"), text_color=COLOR_LIGHT).pack(pady=(0, 10))

        # Graficos (solo si tiene permisos y hay datos)
        if self.current_user and check_permission(self.current_user[2], 'ver_estadisticas'):
            try:
                charts_frame = ctk.CTkFrame(self.main_frame)
                charts_frame.pack(fill="both", expand=True, padx=20, pady=10)
                
                # Configurar grid para graficos
                charts_frame.columnconfigure(0, weight=1)
                charts_frame.columnconfigure(1, weight=1)
                charts_frame.rowconfigure(0, weight=1)
                charts_frame.rowconfigure(1, weight=1)
                
                # Grafico 1: Top libros
                self._create_chart_top_libros(charts_frame)
                
                # Grafico 2: Prestamos por genero
                self._create_chart_prestamos_genero(charts_frame)
                
                # Grafico 3: Actividad semanal
                self._create_chart_actividad_semanal(charts_frame)
            except Exception as e:
                # Si hay error en graficos, mostrar mensaje
                error_label = ctk.CTkLabel(self.main_frame, 
                                         text=f"Error al cargar graficos: {str(e)}",
                                         text_color=COLOR_WARNING)
                error_label.pack(pady=20)

    def _create_chart_top_libros(self, parent):
        try:
            frame = ctk.CTkFrame(parent)
            frame.grid(row=0, column=0, padx=5, pady=5, sticky="nsew")
            
            ctk.CTkLabel(frame, text="Top 5 Libros Mas Prestados", 
                        font=ctk.CTkFont(size=14, weight="bold")).pack(pady=10)
            
            fig, ax = plt.subplots(figsize=(5, 3))
            top_libros = obtener_top_libros(5)
            
            if top_libros:
                titulos = [libro[0][:15] + '...' if len(libro[0]) > 15 else libro[0] for libro in top_libros]
                prestamos = [libro[1] for libro in top_libros]
                
                bars = ax.bar(titulos, prestamos, color=COLOR_PRIMARY)
                ax.set_ylabel('Numero de Prestamos')
                ax.tick_params(axis='x', rotation=45)
                
                # Anhadir valores en las barras
                for bar in bars:
                    height = bar.get_height()
                    ax.text(bar.get_x() + bar.get_width()/2., height,
                           f'{int(height)}', ha='center', va='bottom')
                
                plt.tight_layout()
                
                canvas = FigureCanvasTkAgg(fig, frame)
                canvas.draw()
                canvas.get_tk_widget().pack(fill="both", expand=True)
            else:
                ctk.CTkLabel(frame, text="No hay datos disponibles", 
                            text_color=COLOR_WARNING).pack(pady=20)
        except Exception as e:
            ctk.CTkLabel(frame, text=f"Error: {str(e)}", 
                        text_color=COLOR_DANGER).pack(pady=20)

    def _create_chart_prestamos_genero(self, parent):
        try:
            frame = ctk.CTkFrame(parent)
            frame.grid(row=0, column=1, padx=5, pady=5, sticky="nsew")
            
            ctk.CTkLabel(frame, text="Prestamos por Genero", 
                        font=ctk.CTkFont(size=14, weight="bold")).pack(pady=10)
            
            fig, ax = plt.subplots(figsize=(5, 3))
            datos = obtener_prestamos_por_genero()
            
            if datos:
                generos = [dato[0] or 'Sin genero' for dato in datos]
                cantidades = [dato[1] for dato in datos]
                
                ax.pie(cantidades, labels=generos, autopct='%1.1f%%', startangle=90)
                ax.axis('equal')
                
                plt.tight_layout()
                
                canvas = FigureCanvasTkAgg(fig, frame)
                canvas.draw()
                canvas.get_tk_widget().pack(fill="both", expand=True)
            else:
                ctk.CTkLabel(frame, text="No hay datos disponibles", 
                            text_color=COLOR_WARNING).pack(pady=20)
        except Exception as e:
            ctk.CTkLabel(frame, text=f"Error: {str(e)}", 
                        text_color=COLOR_DANGER).pack(pady=20)

    def _create_chart_actividad_semanal(self, parent):
        try:
            frame = ctk.CTkFrame(parent)
            frame.grid(row=1, column=0, columnspan=2, padx=5, pady=5, sticky="nsew")
            
            ctk.CTkLabel(frame, text="Actividad Semanal", 
                        font=ctk.CTkFont(size=14, weight="bold")).pack(pady=10)
            
            fig, ax = plt.subplots(figsize=(10, 3))
            actividad = obtener_actividad_semanal()
            
            if actividad:
                fechas = [datetime.strptime(str(dato[0]), '%Y-%m-%d').strftime('%d/%m') for dato in actividad]
                prestamos = [dato[1] for dato in actividad]
                
                ax.plot(fechas, prestamos, marker='o', color=COLOR_SECONDARY, linewidth=2)
                ax.set_ylabel('Prestamos')
                ax.grid(True, alpha=0.3)
                
                plt.tight_layout()
                
                canvas = FigureCanvasTkAgg(fig, frame)
                canvas.draw()
                canvas.get_tk_widget().pack(fill="both", expand=True)
            else:
                ctk.CTkLabel(frame, text="No hay datos disponibles", 
                            text_color=COLOR_WARNING).pack(pady=20)
        except Exception as e:
            ctk.CTkLabel(frame, text=f"Error: {str(e)}", 
                        text_color=COLOR_DANGER).pack(pady=20)

    def _build_main_home(self):
        """Vista principal del catalogo de libros"""
        self._clear_main()
        
        # Header principal
        header_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header_frame.pack(fill="x", padx=20, pady=(15, 10))
        
        ctk.CTkLabel(header_frame, 
                    text="CATALOGO DE LIBROS", 
                    font=ctk.CTkFont(size=24, weight="bold"),
                    text_color=COLOR_LIGHT).pack(side="left")

        # Panel de busqueda
        search_frame = ctk.CTkFrame(self.main_frame, fg_color=COLOR_DARK, corner_radius=10)
        search_frame.pack(fill="x", padx=20, pady=10)
        
        ctk.CTkLabel(search_frame, 
                    text="BUSCAR LIBROS", 
                    font=ctk.CTkFont(size=16, weight="bold"),
                    text_color=COLOR_LIGHT).pack(anchor="w", padx=15, pady=(10, 5))
        
        search_controls = ctk.CTkFrame(search_frame, fg_color="transparent")
        search_controls.pack(fill="x", padx=15, pady=(5, 15))
        
        ctk.CTkLabel(search_controls, text="Titulo:").grid(row=0, column=0, padx=(0, 5), pady=5, sticky="w")
        self.entry_search_title = ctk.CTkEntry(search_controls, width=200, placeholder_text="Ej: Cien anos de soledad")
        self.entry_search_title.grid(row=0, column=1, padx=5, pady=5, sticky="w")
        
        ctk.CTkLabel(search_controls, text="Genero:").grid(row=0, column=2, padx=(20, 5), pady=5, sticky="w")
        self.entry_search_genre = ctk.CTkEntry(search_controls, width=160, placeholder_text="Ej: Novela, Ciencia")
        self.entry_search_genre.grid(row=0, column=3, padx=5, pady=5, sticky="w")
        
        ctk.CTkButton(search_controls, 
                     text="Buscar", 
                     command=self.refresh_libros,
                     fg_color=COLOR_PRIMARY,
                     width=100).grid(row=0, column=4, padx=(20, 0), pady=5)

        # Treeview para libros
        tree_container = ctk.CTkFrame(self.main_frame, corner_radius=10)
        tree_container.pack(expand=True, fill="both", padx=20, pady=(0, 15))
        
        # Header del treeview
        tree_header = ctk.CTkFrame(tree_container, fg_color=COLOR_PRIMARY, corner_radius=10)
        tree_header.pack(fill="x", padx=2, pady=2)
        
        ctk.CTkLabel(tree_header, 
                    text="LISTA DE LIBROS DISPONIBLES", 
                    font=ctk.CTkFont(size=14, weight="bold"),
                    text_color=COLOR_LIGHT).pack(pady=8)

        # Treeview con scrollbar
        tree_frame = ctk.CTkFrame(tree_container)
        tree_frame.pack(expand=True, fill="both", padx=2, pady=2)
        
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", 
                       background="#2a2a2a", 
                       foreground=COLOR_LIGHT,
                       fieldbackground="#2a2a2a",
                       rowheight=25,
                       font=('Arial', 10))
        style.configure("Treeview.Heading", 
                       background=COLOR_DARK, 
                       foreground=COLOR_LIGHT,
                       font=('Arial', 11, 'bold'))
        style.map('Treeview', background=[('selected', COLOR_PRIMARY)])

        cols = ("id", "titulo", "anio", "genero", "disponible")
        self.tree = ttk.Treeview(tree_frame, columns=cols, show="headings", style="Treeview")
        
        # Configurar columnas
        self.tree.heading("id", text="ID")
        self.tree.heading("titulo", text="TITULO")
        self.tree.heading("anio", text="ANO")
        self.tree.heading("genero", text="GENERO")
        self.tree.heading("disponible", text="DISPONIBLE")
        
        self.tree.column("id", width=50, anchor="center")
        self.tree.column("titulo", width=300, anchor="w")
        self.tree.column("anio", width=80, anchor="center")
        self.tree.column("genero", width=150, anchor="w")
        self.tree.column("disponible", width=100, anchor="center")
        
        self.tree.pack(side="left", expand=True, fill="both")

        # Scrollbar
        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")

        # Panel de acciones
        action_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        action_frame.pack(fill="x", padx=20, pady=(5, 15))
        
        ctk.CTkButton(action_frame, 
                     text="Prestar libro seleccionado", 
                     command=self.prestar_seleccionado,
                     fg_color=COLOR_SUCCESS,
                     hover_color="#219653",
                     height=40).pack(side="left", padx=5)
        
        ctk.CTkButton(action_frame, 
                     text="Devolver libro seleccionado", 
                     command=self.devolver_seleccionado,
                     fg_color=COLOR_WARNING,
                     hover_color="#D68910",
                     height=40).pack(side="left", padx=5)
        
        ctk.CTkButton(action_frame, 
                     text="Ver historial de usuario", 
                     command=self.ver_historial_usuario_popup,
                     fg_color=COLOR_SECONDARY,
                     hover_color="#7D2A5C",
                     height=40).pack(side="left", padx=5)

        # Llenar libros
        self.refresh_libros()

    def _create_dialog_header(self, dlg, title, icon=""):
        header = ctk.CTkFrame(dlg, fg_color=COLOR_PRIMARY, corner_radius=8)
        header.pack(fill="x", padx=10, pady=10)
        ctk.CTkLabel(header, 
                    text=f"{icon} {title}", 
                    font=ctk.CTkFont(size=18, weight="bold"),
                    text_color=COLOR_LIGHT).pack(pady=12)

    # FUNCION PARA MOSTRAR/OCULTAR CONTRASENA
    def _toggle_password_visibility(self, entry, check_var):
        if check_var.get():
            entry.configure(show="")
        else:
            entry.configure(show="•")

    # DIALOGO LOGIN CORREGIDO
    def open_login(self):
        dlg = ctk.CTkToplevel(self)
        dlg.title("Iniciar sesion")
        dlg.geometry("700x700")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()

        self._create_dialog_header(dlg, "INICIAR SESION", "")
        
        form_frame = ctk.CTkFrame(dlg, fg_color="transparent")
        form_frame.pack(fill="both", expand=True, padx=40, pady=20)
        
        ctk.CTkLabel(form_frame, text="Correo electronico:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(10, 5))
        ent_correo = ctk.CTkEntry(form_frame, width=350, placeholder_text="Ej: usuario@biblioteca.com")
        ent_correo.pack(fill="x", pady=(0, 15))
        
        ctk.CTkLabel(form_frame, text="Contrasena:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(5, 5))
        ent_pass = ctk.CTkEntry(form_frame, width=350, show="•", placeholder_text="Ingrese su contrasena")
        ent_pass.pack(fill="x", pady=(0, 10))
        
        # Casilla para mostrar contrasena en login
        show_pass_var = ctk.BooleanVar()
        chk_show_pass = ctk.CTkCheckBox(form_frame, text="Mostrar contrasena", variable=show_pass_var,
                                       command=lambda: self._toggle_password_visibility(ent_pass, show_pass_var))
        chk_show_pass.pack(anchor="w", pady=(5, 25))

        # --- BOTON: LOGIN CON TARJETA RFID ---
        ctk.CTkButton(form_frame,
                     text='Iniciar Sesion con Tarjeta RFID',
                     fg_color=COLOR_SECONDARY,
                     hover_color='#7D2A5C',
                     height=45,
                     command=self.login_con_tarjeta).pack(fill='x', pady=10)

        def enviar():
            correo = ent_correo.get().strip()
            password = ent_pass.get().strip()
            if not (correo and password):
                messagebox.showwarning("Datos incompletos", "Ingrese correo y contrasena")
                return
            
            user = login_db(correo, password)
            if user:
                self.current_user = user
                self.lbl_user.configure(text=f" {user[1]}\n({user[2]})", text_color=COLOR_SUCCESS)
                self.btn_login.configure(text="Cerrar sesion", command=self.logout)
                dlg.destroy()
                messagebox.showinfo("Exito", f"¡Bienvenido/a {user[1]}!")
                self._build_dashboard()

        ctk.CTkButton(form_frame, 
                     text="Iniciar Sesion", 
                     command=enviar,
                     fg_color=COLOR_PRIMARY,
                     height=45).pack(fill="x", pady=10)
        
        # Anhadir enlace a registro publico
        ctk.CTkButton(form_frame, 
                     text="¿No tienes cuenta? Registrate aqui", 
                     command=lambda: [dlg.destroy(), self.open_registro_publico()],
                     fg_color="transparent",
                     hover_color="#2a2a2a",
                     height=35).pack(fill="x", pady=5)

    def login_con_tarjeta(self):
        """Permite el acceso usando tarjeta RFID"""
        global ser
        
        # Verificar conexión
        if not verificar_conexion_rfid():
            messagebox.showerror("Error", "Lector RFID no detectado o no pudo abrirse el puerto.")
            return
        limpiar_buffer_rfid()
        messagebox.showinfo("Lectura RFID", "Pase su tarjeta por el lector...")
        
        tag = None
        for _ in range(50):  # espera ~10 segundos
            tag = leer_tarjeta_rfid()
            if tag:
                print(f"Tag leído: {tag}")  # Debug
                break
            self.update()
            time.sleep(0.2)

        if not tag:
            messagebox.showwarning("Sin lectura", "No se detectó ninguna tarjeta RFID.")
            return

        # Mostrar el tag leído para debug
        print(f"Tag procesado: {tag}")
        
        user = login_rfid(tag)
        if user:
            self.current_user = user
            self.lbl_user.configure(text=f"{user[1]}\n({user[2]})", text_color=COLOR_SUCCESS)
            self.btn_login.configure(text="Cerrar sesion", command=self.logout)
            messagebox.showinfo("Bienvenido", f"Acceso concedido: {user[1]} ({user[2]})")
            self._build_dashboard()
        else:
            # Debug: mostrar qué tag se está buscando
            messagebox.showerror("Error", f"Tag '{tag}' no encontrado en la base de datos.")

    # FUNCION LOGOUT ANHADIDA
    def logout(self):
        self.current_user = None
        self.lbl_user.configure(text="No has iniciado sesion", text_color=COLOR_WARNING)
        self.btn_login.configure(text="Iniciar sesion", command=self.open_login)
        messagebox.showinfo("Sesion cerrada", "Has cerrado sesion correctamente")
        self._build_dashboard()

    # DIALOGO REGISTRO PUBLICO - CORREGIDO
    def open_registro_publico(self):
        """Dialogo de registro publico para nuevos usuarios"""
        dlg = ctk.CTkToplevel(self)
        dlg.title("Registro de Usuario")
        dlg.geometry("800x700")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()

        self._create_dialog_header(dlg, "REGISTRO DE NUEVO USUARIO", "")
        
        # Frame principal
        main_frame = ctk.CTkFrame(dlg, fg_color="transparent")
        main_frame.pack(fill="both", expand=True, padx=20, pady=10)
        
        form_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        form_frame.pack(fill="both", expand=True)
        
        # Campos del formulario
        ctk.CTkLabel(form_frame, text="Nombre completo:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(10, 5))
        entry_nombre = ctk.CTkEntry(form_frame, placeholder_text="Ej: Juan Perez")
        entry_nombre.pack(fill="x", pady=(0, 15))
        
        ctk.CTkLabel(form_frame, text="Correo electronico:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(5, 5))
        entry_correo = ctk.CTkEntry(form_frame, placeholder_text="Ej: juan@email.com")
        entry_correo.pack(fill="x", pady=(0, 15))
        
        ctk.CTkLabel(form_frame, text="Contrasena:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(5, 5))
        entry_password = ctk.CTkEntry(form_frame, show="•", placeholder_text="Minimo 6 caracteres")
        entry_password.pack(fill="x", pady=(0, 15))
        
        ctk.CTkLabel(form_frame, text="Confirmar contrasena:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(5, 5))
        entry_confirmar = ctk.CTkEntry(form_frame, show="•", placeholder_text="Repita la contrasena")
        entry_confirmar.pack(fill="x", pady=(0, 15))

        # Tipo de usuario
        ctk.CTkLabel(form_frame, text="Tipo de usuario:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(15, 5))
        tipo_var = ctk.StringVar(value="Estudiante")
        tipo_frame = ctk.CTkFrame(form_frame, fg_color="transparent")
        tipo_frame.pack(fill="x", pady=(0, 15))
        ctk.CTkRadioButton(tipo_frame, text="Estudiante", variable=tipo_var, value="Estudiante").pack(side="left", padx=(0, 10))

        # Casilla para mostrar contrasenas
        show_pass_var = ctk.BooleanVar()
        chk_show_pass = ctk.CTkCheckBox(form_frame, text="Mostrar contrasenas", variable=show_pass_var,
                                       command=lambda: self._toggle_password_visibility_registro(entry_password, entry_confirmar, show_pass_var))
        chk_show_pass.pack(anchor="w", pady=(10, 20))

        def enviar():
            nombre = entry_nombre.get().strip()
            correo = entry_correo.get().strip()
            password = entry_password.get().strip()
            confirmar = entry_confirmar.get().strip()
            tipo = tipo_var.get()

            # Validaciones
            if not all([nombre, correo, password, confirmar]):
                messagebox.showwarning("Datos incompletos", "Complete todos los campos")
                return
            
            if password != confirmar:
                messagebox.showerror("Error", "Las contrasenas no coinciden")
                return
            
            if len(password) < 6:
                messagebox.showerror("Error", "La contrasena debe tener al menos 6 caracteres")
                return
            
            if registrar_usuario_publico(nombre, correo, tipo, password):
                dlg.destroy()

        # BOTON DE REGISTRO - POSICION CORRECTA
        btn_registrar = ctk.CTkButton(form_frame, 
                                     text="Registrarse", 
                                     command=enviar,
                                     fg_color=COLOR_SUCCESS,
                                     height=40)
        btn_registrar.pack(fill="x", pady=20)

        # Funcion para mostrar/ocultar contrasenas en este dialogo
        def _toggle_password_visibility_registro(pass_entry, confirm_entry, check_var):
            if check_var.get():
                pass_entry.configure(show="")
                confirm_entry.configure(show="")
            else:
                pass_entry.configure(show="•")
                confirm_entry.configure(show="•")

        self._toggle_password_visibility_registro = _toggle_password_visibility_registro

    # DIALOGO REGISTRAR USUARIO (ADMIN) - CORREGIDO
    def open_registrar_usuario(self):
        dlg = ctk.CTkToplevel(self)
        dlg.title("Registrar Usuario")
        dlg.geometry("900x700")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()

        self._create_dialog_header(dlg, "REGISTRAR NUEVO USUARIO", "")
        
        # Frame principal
        main_frame = ctk.CTkFrame(dlg, fg_color="transparent")
        main_frame.pack(fill="both", expand=True, padx=20, pady=10)
        
        form_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        form_frame.pack(fill="both", expand=True)
        
        # Campos del formulario
        ctk.CTkLabel(form_frame, text="Nombre completo:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(10, 5))
        entry_nombre = ctk.CTkEntry(form_frame, placeholder_text="Ej: Juan Perez")
        entry_nombre.pack(fill="x", pady=(0, 15))
        
        ctk.CTkLabel(form_frame, text="Correo electronico:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(5, 5))
        entry_correo = ctk.CTkEntry(form_frame, placeholder_text="Ej: juan@email.com")
        entry_correo.pack(fill="x", pady=(0, 15))
        
        ctk.CTkLabel(form_frame, text="Tipo de usuario:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(5, 5))
        tipo_var = ctk.StringVar(value="Estudiante")
        combo_tipo = ctk.CTkComboBox(form_frame, 
                                   values=["Estudiante", "Bibliotecario", "Administrador"],
                                   variable=tipo_var)
        combo_tipo.pack(fill="x", pady=(0, 15))
        
        ctk.CTkLabel(form_frame, text="Contrasena:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(5, 5))
        entry_password = ctk.CTkEntry(form_frame, show="•", placeholder_text="Minimo 6 caracteres")
        entry_password.pack(fill="x", pady=(0, 15))
        
        ctk.CTkLabel(form_frame, text="Confirmar contrasena:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(5, 5))
        entry_confirmar = ctk.CTkEntry(form_frame, show="•", placeholder_text="Repita la contrasena")
        entry_confirmar.pack(fill="x", pady=(0, 15))

        # Casilla para mostrar contrasenas
        show_pass_var = ctk.BooleanVar()
        chk_show_pass = ctk.CTkCheckBox(form_frame, text="Mostrar contrasenas", variable=show_pass_var,
                                       command=lambda: self._toggle_password_visibility_admin(entry_password, entry_confirmar, show_pass_var))
        chk_show_pass.pack(anchor="w", pady=(15, 20))

        def enviar():
            nombre = entry_nombre.get().strip()
            correo = entry_correo.get().strip()
            tipo = tipo_var.get()
            password = entry_password.get().strip()
            confirmar = entry_confirmar.get().strip()
            
            # Validaciones
            if not all([nombre, correo, tipo, password, confirmar]):
                messagebox.showwarning("Datos incompletos", "Complete todos los campos")
                return
            
            if password != confirmar:
                messagebox.showerror("Error", "Las contrasenas no coinciden")
                return
            
            if len(password) < 6:
                messagebox.showerror("Error", "La contrasena debe tener al menos 6 caracteres")
                return
            
            # Validar tipo de usuario
            tipos_validos = ['Estudiante', 'Bibliotecario', 'Administrador']
            if tipo not in tipos_validos:
                messagebox.showerror("Error", f"Tipo de usuario invalido. Use: {', '.join(tipos_validos)}")
                return
            
            if registrar_usuario_db(nombre, correo, tipo, password, self.current_user):
                dlg.destroy()

        # BOTON DE REGISTRO - POSICION CORRECTA
        btn_registrar = ctk.CTkButton(form_frame, 
                                     text="Registrar Usuario", 
                                     command=enviar,
                                     fg_color=COLOR_SUCCESS,
                                     height=40)
        btn_registrar.pack(fill="x", pady=20)

        # Funcion para mostrar/ocultar contrasenas en este dialogo
        def _toggle_password_visibility_admin(pass_entry, confirm_entry, check_var):
            if check_var.get():
                pass_entry.configure(show="")
                confirm_entry.configure(show="")
            else:
                pass_entry.configure(show="•")
                confirm_entry.configure(show="•")

        self._toggle_password_visibility_admin = _toggle_password_visibility_admin

    # DIALOGO CAMBIAR CONTRASENA ANHADIDO - CORREGIDO
    def open_cambiar_password(self):
        if not self.current_user:
            messagebox.showwarning("No logueado", "Inicia sesion para cambiar contrasena")
            return
            
        dlg = ctk.CTkToplevel(self)
        dlg.title("Cambiar Contrasena")
        dlg.geometry("700x700")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()

        self._create_dialog_header(dlg, "CAMBIAR CONTRASENA", "")
        
        main_frame = ctk.CTkFrame(dlg, fg_color="transparent")
        main_frame.pack(fill="both", expand=True, padx=40, pady=20)
        
        form_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        form_frame.pack(fill="both", expand=True)
        
        ctk.CTkLabel(form_frame, text="Contrasena actual:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(10, 5))
        ent_actual = ctk.CTkEntry(form_frame, width=350, show="•", placeholder_text="Ingrese su contrasena actual")
        ent_actual.pack(fill="x", pady=(0, 15))
        
        ctk.CTkLabel(form_frame, text="Nueva contrasena:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(5, 5))
        ent_nueva = ctk.CTkEntry(form_frame, width=350, show="•", placeholder_text="Minimo 6 caracteres")
        ent_nueva.pack(fill="x", pady=(0, 15))
        
        ctk.CTkLabel(form_frame, text="Confirmar nueva contrasena:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(5, 5))
        ent_confirmar = ctk.CTkEntry(form_frame, width=350, show="•", placeholder_text="Repita la nueva contrasena")
        ent_confirmar.pack(fill="x", pady=(0, 15))
        
        # Casilla para mostrar contrasenas en cambiar contrasena
        show_pass_var = ctk.BooleanVar()
        chk_show_pass = ctk.CTkCheckBox(form_frame, text="Mostrar contrasenas", variable=show_pass_var,
                                       command=lambda: self._toggle_multiple_passwords_change(
                                           ent_actual, ent_nueva, ent_confirmar, show_pass_var))
        chk_show_pass.pack(anchor="w", pady=(15, 25))

        def cambiar():
            actual = ent_actual.get().strip()
            nueva = ent_nueva.get().strip()
            confirmar = ent_confirmar.get().strip()

            if not all([actual, nueva, confirmar]):
                messagebox.showwarning("Datos incompletos", "Complete todos los campos")
                return
            
            if nueva != confirmar:
                messagebox.showerror("Error", "Las nuevas contrasenas no coinciden")
                return
            
            if len(nueva) < 6:
                messagebox.showerror("Error", "La nueva contrasena debe tener al menos 6 caracteres")
                return
            
            if cambiar_password_db(self.current_user[0], actual, nueva):
                dlg.destroy()

        # Boton de cambiar contrasena
        button_frame = ctk.CTkFrame(form_frame, fg_color="transparent")
        button_frame.pack(fill="x", pady=(10, 0))
        
        ctk.CTkButton(button_frame, 
                     text="Cambiar Contrasena", 
                     command=cambiar,
                     fg_color=COLOR_SUCCESS,
                     height=45).pack(fill="x", pady=10)

    # FUNCION PARA MOSTRAR/OCULTAR CONTRASENAS EN CAMBIAR CONTRASENA
    def _toggle_multiple_passwords_change(self, ent_actual, ent_nueva, ent_confirmar, check_var):
        if check_var.get():
            ent_actual.configure(show="")
            ent_nueva.configure(show="")
            ent_confirmar.configure(show="")
        else:
            ent_actual.configure(show="•")
            ent_nueva.configure(show="•")
            ent_confirmar.configure(show="•")

    # DIALOGO REGISTRAR LIBRO - YA CORRECTO  
    def open_registrar_libro(self):
        dlg = ctk.CTkToplevel(self)
        dlg.title("Registrar Libro")
        dlg.geometry("900x700")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()

        self._create_dialog_header(dlg, "REGISTRAR NUEVO LIBRO", "")
        
        form_frame = ctk.CTkFrame(dlg, fg_color="transparent")
        form_frame.pack(fill="both", expand=True, padx=20, pady=10)
        
        campos = [
            ("Titulo del libro:", "Ej: Cien anos de soledad"),
            ("Ano de publicacion (YYYY):", "Ej: 1967"),
            ("Genero literario:", "Ej: Realismo magico"),
            ("Autor:", "Ej: Gabriel Garcia Marquez"),
            ("Nacionalidad del autor:", "Ej: Colombiana")
        ]
        
        entries = []
        for i, (label, placeholder) in enumerate(campos):
            ctk.CTkLabel(form_frame, text=label, font=ctk.CTkFont(weight="bold")).grid(
                row=i*2, column=0, sticky="w", pady=(15, 5))
            ent = ctk.CTkEntry(form_frame, width=450, placeholder_text=placeholder)
            ent.grid(row=i*2+1, column=0, sticky="ew", pady=(0, 10))
            entries.append(ent)

        def enviar():
            datos = [ent.get().strip() for ent in entries]
            if not (datos[0] and datos[3]):
                messagebox.showwarning("Datos incompletos", "Titulo y autor son obligatorios")
                return
            if registrar_libro_db(*datos, self.current_user):
                dlg.destroy()
                self.refresh_libros()

        # BOTON DE REGISTRO - YA ESTABA CORRECTO
        button_frame = ctk.CTkFrame(form_frame, fg_color="transparent")
        button_frame.grid(row=10, column=0, sticky="ew", pady=(10, 0))
        
        btn_registrar = ctk.CTkButton(button_frame, 
                                     text="Registrar Libro", 
                                     command=enviar,
                                     fg_color=COLOR_SUCCESS,
                                     height=40)
        btn_registrar.pack(fill="x", pady=10)

    # DIALOGO REGISTRAR MAESTRO - YA CORRECTO
    def open_registrar_maestro(self):
        dlg = ctk.CTkToplevel(self)
        dlg.title("Registrar Maestro")
        dlg.geometry("800x500")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()

        self._create_dialog_header(dlg, "REGISTRAR MAESTRO", "")
        
        form_frame = ctk.CTkFrame(dlg, fg_color="transparent")
        form_frame.pack(fill="both", expand=True, padx=40, pady=20)
        
        ctk.CTkLabel(form_frame, text="Nombre del maestro:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(10, 5))
        ent_nombre = ctk.CTkEntry(form_frame, placeholder_text="Ej: Prof. Maria Gonzalez")
        ent_nombre.pack(fill="x", pady=(0, 15))
        
        ctk.CTkLabel(form_frame, text="Materia que imparte:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(5, 5))
        ent_materia = ctk.CTkEntry(form_frame, placeholder_text="Ej: Literatura Espanola")
        ent_materia.pack(fill="x", pady=(0, 25))

        def registrar():
            nombre = ent_nombre.get().strip()
            materia = ent_materia.get().strip()
            if not (nombre and materia):
                messagebox.showwarning("Campos vacios", "Ingrese nombre y materia")
                return
            if registrar_maestro_db(nombre, materia, self.current_user):
                dlg.destroy()

        # BOTON DE REGISTRO - YA ESTABA CORRECTO
        btn_registrar = ctk.CTkButton(form_frame, 
                                     text="Registrar Maestro", 
                                     command=registrar,
                                     fg_color=COLOR_SUCCESS,
                                     height=40)
        btn_registrar.pack(fill="x", pady=10)

    def refresh_libros(self):
        title = self.entry_search_title.get().strip() if hasattr(self, 'entry_search_title') else ""
        genre = self.entry_search_genre.get().strip() if hasattr(self, 'entry_search_genre') else ""
        rows = listar_libros_db(filtro_title=title or None, filtro_genero=genre or None)
        
        if hasattr(self, 'tree'):
            for i in self.tree.get_children():
                self.tree.delete(i)
                
            for r in rows:
                disponible_txt = "Si" if r[4] else "No"
                self.tree.insert("", "end", values=(r[0], r[1], r[2] or "N/A", r[3] or "N/A", disponible_txt))

    def _selected_book_id(self):
        if hasattr(self, 'tree') and self.tree.selection():
            sel = self.tree.selection()
            vals = self.tree.item(sel[0], "values")
            return int(vals[0])
        return None

    def prestar_seleccionado(self):
        if not self.current_user:
            messagebox.showwarning("No logueado", "Inicia sesion para prestar libros")
            return
        id_libro = self._selected_book_id()
        if not id_libro:
            messagebox.showwarning("Selecciona libro", "Selecciona un libro de la lista")
            return
        if prestar_libro_db(self.current_user[0], id_libro, self.current_user):
            self.refresh_libros()

    def devolver_seleccionado(self):
        if not self.current_user:
            messagebox.showwarning("No logueado", "Inicia sesion para devolver libros")
            return
        id_libro = self._selected_book_id()
        if not id_libro:
            messagebox.showwarning("Selecciona libro", "Selecciona un libro de la lista")
            return
        if devolver_libro_db(self.current_user[0], id_libro, self.current_user):
            self.refresh_libros()

    def show_libros_mas_leidos(self):
        rows = obtener_libros_mas_leidos_db(limit=15)
        if not rows:
            messagebox.showinfo("Libros mas leidos", "No hay datos suficientes aun.")
            return
        
        dlg = ScrollableDialog(self, "Libros Mas Leidos", 700, 500)
        
        # Header
        header_frame = ctk.CTkFrame(dlg.scrollable_frame, fg_color=COLOR_PRIMARY, corner_radius=8)
        header_frame.pack(fill="x", padx=10, pady=10)
        ctk.CTkLabel(header_frame, 
                    text="LIBROS MAS LEIDOS", 
                    font=ctk.CTkFont(size=18, weight="bold"),
                    text_color=COLOR_LIGHT).pack(pady=12)
        
        # Contenido
        content_frame = ctk.CTkFrame(dlg.scrollable_frame)
        content_frame.pack(fill="both", expand=True, padx=20, pady=20)
        
        text_widget = tk.Text(content_frame, wrap="word", bg="#2b2b2b", fg=COLOR_LIGHT, 
                             font=("Arial", 11), relief="flat", height=20)
        text_widget.pack(fill="both", expand=True, padx=10, pady=10)
        
        text_widget.insert("1.0", "Ranking de Libros Mas Solicitados:\n\n")
        for i, (title, total) in enumerate(rows, 1):
            text_widget.insert("end", f"{i:2d}. {title}\n")
            text_widget.insert("end", f"    {total} prestamos\n\n")
        
        text_widget.configure(state="disabled")

    def ver_historial_usuario_popup(self):
        if not self.current_user:
            messagebox.showwarning("No logueado", "Inicia sesion para ver historial")
            return
        
        rows = obtener_historial_usuario_db(self.current_user[0], limit=200)
        if not rows:
            messagebox.showinfo("Historial", "No hay movimientos registrados.")
            return
        
        dlg = ScrollableDialog(self, "Historial de Usuario", 800, 500)
        
        # Header
        header_frame = ctk.CTkFrame(dlg.scrollable_frame, fg_color=COLOR_PRIMARY, corner_radius=8)
        header_frame.pack(fill="x", padx=10, pady=10)
        ctk.CTkLabel(header_frame, 
                    text="HISTORIAL DE ACTIVIDAD", 
                    font=ctk.CTkFont(size=18, weight="bold"),
                    text_color=COLOR_LIGHT).pack(pady=12)
        
        # Contenido
        content_frame = ctk.CTkFrame(dlg.scrollable_frame)
        content_frame.pack(fill="both", expand=True, padx=20, pady=20)
        
        text_widget = tk.Text(content_frame, wrap="word", bg="#2b2b2b", fg=COLOR_LIGHT, 
                             font=("Consolas", 10), relief="flat", height=25)
        text_widget.pack(fill="both", expand=True, padx=10, pady=10)
        
        for titulo, accion, fecha in rows:
            try:
                if isinstance(fecha, str):
                    fstr = fecha
                else:
                    fstr = fecha.strftime("%Y-%m-%d %H:%M")
            except Exception:
                fstr = str(fecha)
            
            icon = "" if accion.lower() == "prestamo" else ""
            text_widget.insert("end", f"{icon} {fstr} - {accion:10} - {titulo}\n")
        
        text_widget.configure(state="disabled")

    def show_recomendaciones_popup(self):
        if not self.current_user:
            messagebox.showwarning("No logueado", "Inicia sesion para recibir recomendaciones")
            return
        
        recs = recomendar_por_genero_db(self.current_user[0], limit=8)
        if not recs:
            messagebox.showinfo("Recomendaciones", "No hay suficientes datos para recomendaciones.")
            return
        
        dlg = ScrollableDialog(self, "Recomendaciones", 600, 400)
        
        # Header
        header_frame = ctk.CTkFrame(dlg.scrollable_frame, fg_color=COLOR_PRIMARY, corner_radius=8)
        header_frame.pack(fill="x", padx=10, pady=10)
        ctk.CTkLabel(header_frame, 
                    text="RECOMENDACIONES PARA TI", 
                    font=ctk.CTkFont(size=18, weight="bold"),
                    text_color=COLOR_LIGHT).pack(pady=12)
        
        # Contenido
        content_frame = ctk.CTkFrame(dlg.scrollable_frame)
        content_frame.pack(fill="both", expand=True, padx=20, pady=20)
        
        text_widget = tk.Text(content_frame, wrap="word", bg="#2b2b2b", fg=COLOR_LIGHT, 
                             font=("Arial", 12), relief="flat", height=15)
        text_widget.pack(fill="both", expand=True, padx=10, pady=10)
        
        text_widget.insert("1.0", "Basado en tus preferencias:\n\n")
        for id_lib, titulo in recs:
            text_widget.insert("end", f"• {titulo}\n")
        
        text_widget.configure(state="disabled")

    def open_asignar_libro_maestro(self):
        dlg = ctk.CTkToplevel(self)
        dlg.title("Asignar libro a maestro")
        dlg.geometry("600x450")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()

        self._create_dialog_header(dlg, "ASIGNAR LIBRO A MAESTRO", "")
        
        form_frame = ctk.CTkFrame(dlg, fg_color="transparent")
        form_frame.pack(fill="both", expand=True, padx=30, pady=20)

        ctk.CTkLabel(form_frame, text="Seleccionar maestro:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(10, 5))
        maestros = obtener_maestros_db()
        maestro_dict = {f"{m[1]} ({m[2]})": m[0] for m in maestros}
        combo_maestro = ctk.CTkComboBox(form_frame, values=list(maestro_dict.keys()), width=400)
        combo_maestro.pack(fill="x", pady=(0, 20))

        ctk.CTkLabel(form_frame, text="Seleccionar libro:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(5, 5))
        libros = listar_libros_db()
        libro_dict = {f"{l[1]} ({l[3]})": l[0] for l in libros}
        combo_libro = ctk.CTkComboBox(form_frame, values=list(libro_dict.keys()), width=400)
        combo_libro.pack(fill="x", pady=(0, 30))

        def asignar():
            maestro_sel = combo_maestro.get()
            libro_sel = combo_libro.get()
            if not maestro_sel or not libro_sel:
                messagebox.showwarning("Campos vacios", "Seleccione un maestro y un libro")
                return
            id_maestro = maestro_dict[maestro_sel]
            id_libro = libro_dict[libro_sel]
            if asignar_libro_a_maestro_db(id_maestro, id_libro, self.current_user):
                dlg.destroy()

        ctk.CTkButton(form_frame, 
                     text="Asignar Libro", 
                     command=asignar,
                     fg_color=COLOR_SUCCESS,
                     height=40).pack(fill="x", pady=10)

    def open_libros_por_maestro(self):
        dlg = ScrollableDialog(self, "Libros por maestro", 700, 500)
        
        # Header
        header_frame = ctk.CTkFrame(dlg.scrollable_frame, fg_color=COLOR_PRIMARY, corner_radius=8)
        header_frame.pack(fill="x", padx=10, pady=10)
        ctk.CTkLabel(header_frame, 
                    text="LIBROS ASIGNADOS POR MAESTRO", 
                    font=ctk.CTkFont(size=18, weight="bold"),
                    text_color=COLOR_LIGHT).pack(pady=12)

        main_frame = ctk.CTkFrame(dlg.scrollable_frame, fg_color="transparent")
        main_frame.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(main_frame, text="Seleccione un maestro:", font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", pady=(0, 10))

        maestros = obtener_maestros_db()
        if not maestros:
            ctk.CTkLabel(main_frame, text="No hay maestros registrados.", text_color=COLOR_WARNING).pack(pady=20)
            return

        maestro_dict = {f"{m[1]} ({m[2]})": m[0] for m in maestros}
        combo = ctk.CTkComboBox(main_frame, values=list(maestro_dict.keys()), width=400)
        combo.pack(fill="x", pady=(0, 15))

        # Frame para el texto con scroll interno
        text_frame = ctk.CTkFrame(main_frame)
        text_frame.pack(fill="both", expand=True, pady=(10, 0))
        
        text_frame.grid_rowconfigure(0, weight=1)
        text_frame.grid_columnconfigure(0, weight=1)

        text_widget = tk.Text(text_frame, wrap="word", bg="#2b2b2b", fg=COLOR_LIGHT, 
                             font=("Arial", 11), relief="flat", height=15)
        text_widget.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

        scrollbar = ttk.Scrollbar(text_frame, orient="vertical", command=text_widget.yview)
        text_widget.configure(yscrollcommand=scrollbar.set)
        scrollbar.grid(row=0, column=1, sticky="ns")

        def mostrar_libros():
            text_widget.delete("1.0", "end")
            sel = combo.get()
            if not sel:
                text_widget.insert("end", "Seleccione un maestro de la lista.")
                return
            
            id_maestro = maestro_dict.get(sel)
            if id_maestro is None:
                text_widget.insert("end", "Maestro invalido.")
                return
            
            libros = obtener_libros_por_maestro_db(id_maestro)
            if not libros:
                text_widget.insert("end", f"El maestro seleccionado no tiene libros asignados.")
                return
            
            text_widget.insert("end", f"Libros asignados a {sel}:\n\n")
            for titulo, genero, anio in libros:
                text_widget.insert("end", f"• {titulo}\n")
                text_widget.insert("end", f"  Genero: {genero or 'No especificado'}\n")
                text_widget.insert("end", f"  Ano: {anio or 'No especificado'}\n\n")

        ctk.CTkButton(main_frame, 
                     text="Ver Libros Asignados", 
                     command=mostrar_libros,
                     fg_color=COLOR_PRIMARY,
                     height=35).pack(pady=10)

    def open_exportar_reportes(self):
        if not self.current_user or not check_permission(self.current_user[2], 'exportar_reportes'):
            messagebox.showerror("Permiso denegado", "No tiene permisos para exportar reportes")
            return
            
        dlg = ScrollableDialog(self, "Exportar Reportes", 550, 450)
        
        # Header
        header_frame = ctk.CTkFrame(dlg.scrollable_frame, fg_color=COLOR_PRIMARY, corner_radius=8)
        header_frame.pack(fill="x", padx=10, pady=10)
        ctk.CTkLabel(header_frame, 
                    text="EXPORTAR REPORTES", 
                    font=ctk.CTkFont(size=18, weight="bold"),
                    text_color=COLOR_LIGHT).pack(pady=12)
        
        form_frame = ctk.CTkFrame(dlg.scrollable_frame, fg_color="transparent")
        form_frame.pack(fill="both", expand=True, padx=30, pady=20)
        
        # Tipo de reporte
        ctk.CTkLabel(form_frame, text="Tipo de Reporte:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(10, 5))
        report_types = ["Libros mas leidos", "Historial de usuario", "Prestamos vencidos", "Estadisticas generales"]
        combo_reporte = ctk.CTkComboBox(form_frame, values=report_types, width=400)
        combo_reporte.pack(fill="x", pady=(0, 20))
        
        # Formato
        ctk.CTkLabel(form_frame, text="Formato:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(5, 5))
        formato_var = ctk.StringVar(value="CSV")
        ctk.CTkRadioButton(form_frame, text="CSV", variable=formato_var, value="CSV").pack(anchor="w")
        ctk.CTkRadioButton(form_frame, text="JSON", variable=formato_var, value="JSON").pack(anchor="w")
        
        def exportar():
            tipo_reporte = combo_reporte.get()
            formato = formato_var.get()
            
            if not tipo_reporte:
                messagebox.showwarning("Error", "Seleccione un tipo de reporte")
                return
                
            fecha = datetime.now().strftime("%Y%m%d_%H%M%S")
            nombre_archivo = f"reporte_{tipo_reporte.lower().replace(' ', '_')}_{fecha}.{formato.lower()}"
            
            if tipo_reporte == "Libros mas leidos":
                datos = obtener_libros_mas_leidos_db(50)
                headers = ["Titulo", "Total Prestamos"]
            elif tipo_reporte == "Historial de usuario":
                if not self.current_user:
                    messagebox.showerror("Error", "Debe iniciar sesion")
                    return
                datos = obtener_historial_usuario_db(self.current_user[0], 1000)
                headers = ["Titulo", "Accion", "Fecha"]
            elif tipo_reporte == "Prestamos vencidos":
                datos = obtener_prestamos_vencidos()
                headers = ["ID", "Usuario", "Libro", "Fecha Prestamo", "Fecha Limite"]
            else:
                datos = [list(item) for item in obtener_estadisticas_generales().items()]
                headers = ["Metrica", "Valor"]
            
            if formato == "CSV":
                success = exportar_csv(datos, nombre_archivo, headers)
            else:
                success = exportar_json(datos, nombre_archivo)
                
            if success:
                messagebox.showinfo("Exito", f"Reporte exportado: {nombre_archivo}")
                dlg.destroy()

        ctk.CTkButton(form_frame, 
                     text="Exportar Reporte", 
                     command=exportar,
                     fg_color=COLOR_SUCCESS,
                     height=40).pack(fill="x", pady=20)

    def open_backup_restore(self):
        if not self.current_user and not check_permission(self.current_user[2], 'backup_restore'):
            messagebox.showerror("Permiso denegado", "Solo administradores pueden hacer backup/restore")
            return
            
        dlg = ctk.CTkToplevel(self)
        dlg.title("Backup/Restore Base de Datos")
        dlg.geometry("500x300")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()
        
        self._create_dialog_header(dlg, "BACKUP & RESTORE", "")
        
        form_frame = ctk.CTkFrame(dlg, fg_color="transparent")
        form_frame.pack(fill="both", expand=True, padx=30, pady=20)
        
        def hacer_backup():
            if backup_database():
                dlg.destroy()
        
        def hacer_restore():
            archivo = filedialog.askopenfilename(
                title="Seleccionar archivo de backup",
                filetypes=[("SQL files", "*.sql"), ("All files", "*.*")]
            )
            if archivo:
                if restore_database(archivo):
                    dlg.destroy()
        
        ctk.CTkButton(form_frame, 
                     text="Crear Backup", 
                     command=hacer_backup,
                     fg_color=COLOR_PRIMARY,
                     height=45).pack(fill="x", pady=10)
        
        ctk.CTkButton(form_frame, 
                     text="Restaurar Backup", 
                     command=hacer_restore,
                     fg_color=COLOR_WARNING,
                     height=45).pack(fill="x", pady=10)

    def show_prestamos_vencidos(self):
        prestamos = obtener_prestamos_vencidos()
        
        dlg = ctk.CTkToplevel(self)
        dlg.title("Prestamos Vencidos")
        dlg.geometry("800x400")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()
        
        self._create_dialog_header(dlg, "PRESTAMOS VENCIDOS", "")
        
        if not prestamos:
            ctk.CTkLabel(dlg, text="No hay prestamos vencidos", 
                        font=ctk.CTkFont(size=16),
                        text_color=COLOR_SUCCESS).pack(pady=50)
            return
        
        # Treeview para prestamos vencidos
        tree_frame = ctk.CTkFrame(dlg)
        tree_frame.pack(fill="both", expand=True, padx=20, pady=20)
        
        cols = ("usuario", "libro", "fecha_prestamo", "fecha_limite", "dias_vencido")
        tree = ttk.Treeview(tree_frame, columns=cols, show="headings")
        
        tree.heading("usuario", text="Usuario")
        tree.heading("libro", text="Libro")
        tree.heading("fecha_prestamo", text="Fecha Prestamo")
        tree.heading("fecha_limite", text="Fecha Limite")
        tree.heading("dias_vencido", text="Dias Vencido")
        
        for col in cols:
            tree.column(col, width=120)
        
        for prestamo in prestamos:
            dias_vencido = (datetime.now().date() - prestamo[4]).days
            tree.insert("", "end", values=(
                prestamo[1], 
                prestamo[2], 
                prestamo[3], 
                prestamo[4],
                f"{dias_vencido} dias"
            ))
        
        tree.pack(side="left", fill="both", expand=True)
        
        # Scrollbar
        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")

    def open_gestionar_tags(self):
        """Ventana para gestionar tags RFID de usuarios"""
        if not self.current_user or not check_permission(self.current_user[2], 'gestionar_usuarios'):
            messagebox.showerror("Permiso denegado", "No tiene permisos para gestionar tags RFID")
            return
            
        dlg = ctk.CTkToplevel(self)
        dlg.title("Gestionar Tags RFID")
        dlg.geometry("800x600")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()

        self._create_dialog_header(dlg, "GESTIONAR TAGS RFID", "")
        
        main_frame = ctk.CTkFrame(dlg, fg_color="transparent")
        main_frame.pack(fill="both", expand=True, padx=20, pady=20)
        
        # Obtener usuarios
        conn = get_connection()
        if not conn:
            return
            
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT id_usuario, nombre, correo, tipo, rfid_tag FROM Usuario ORDER BY nombre")
            usuarios = cursor.fetchall()
            
            # Treeview para usuarios
            tree_frame = ctk.CTkFrame(main_frame)
            tree_frame.pack(fill="both", expand=True, pady=(0, 20))
            
            cols = ("id", "nombre", "correo", "tipo", "rfid_tag")
            tree = ttk.Treeview(tree_frame, columns=cols, show="headings", height=10)
            
            tree.heading("id", text="ID")
            tree.heading("nombre", text="Nombre")
            tree.heading("correo", text="Correo")
            tree.heading("tipo", text="Tipo")
            tree.heading("rfid_tag", text="Tag RFID")
            
            tree.column("id", width=50)
            tree.column("nombre", width=150)
            tree.column("correo", width=150)
            tree.column("tipo", width=100)
            tree.column("rfid_tag", width=150)
            
            for usuario in usuarios:
                tree.insert("", "end", values=usuario)
            
            tree.pack(side="left", fill="both", expand=True)
            
            # Scrollbar
            vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=vsb.set)
            vsb.pack(side="right", fill="y")
            
            # Botones de accion
            button_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
            button_frame.pack(fill="x", pady=10)
            
            def asignar_tag():
                selection = tree.selection()
                if not selection:
                    messagebox.showwarning("Seleccionar", "Seleccione un usuario de la lista")
                    return
                    
                item = tree.item(selection[0])
                usuario_id = item['values'][0]
                usuario_nombre = item['values'][1]
                
                messagebox.showinfo("Lectura RFID", f"Pase la tarjeta RFID para asignar a {usuario_nombre}...")
                
                tag = None
                for _ in range(50):
                    tag = leer_tarjeta_rfid()
                    if tag:
                        break
                    dlg.update()
                    time.sleep(0.2)
                
                if not tag:
                    messagebox.showwarning("Sin lectura", "No se detectó ninguna tarjeta RFID.")
                    return
                
                if asignar_tag_a_usuario(usuario_id, tag):
                    # Actualizar treeview
                    for item in tree.get_children():
                        tree.delete(item)
                    cursor.execute("SELECT id_usuario, nombre, correo, tipo, rfid_tag FROM Usuario ORDER BY nombre")
                    nuevos_usuarios = cursor.fetchall()
                    for usuario in nuevos_usuarios:
                        tree.insert("", "end", values=usuario)
            
            def quitar_tag():
                selection = tree.selection()
                if not selection:
                    messagebox.showwarning("Seleccionar", "Seleccione un usuario de la lista")
                    return
                    
                item = tree.item(selection[0])
                usuario_id = item['values'][0]
                usuario_nombre = item['values'][1]
                
                if not item['values'][4]:  # Si no tiene tag
                    messagebox.showwarning("Sin tag", "Este usuario no tiene tag RFID asignado")
                    return
                
                if messagebox.askyesno("Confirmar", f"¿Quitar tag RFID de {usuario_nombre}?"):
                    if asignar_tag_a_usuario(usuario_id, None):  # Asignar None para quitar
                        # Actualizar treeview
                        for item in tree.get_children():
                            tree.delete(item)
                        cursor.execute("SELECT id_usuario, nombre, correo, tipo, rfid_tag FROM Usuario ORDER BY nombre")
                        nuevos_usuarios = cursor.fetchall()
                        for usuario in nuevos_usuarios:
                            tree.insert("", "end", values=usuario)
            
            ctk.CTkButton(button_frame, 
                         text="Asignar Tag RFID", 
                         command=asignar_tag,
                         fg_color=COLOR_SUCCESS,
                         width=150).pack(side="left", padx=5)
            
            ctk.CTkButton(button_frame, 
                         text="Quitar Tag RFID", 
                         command=quitar_tag,
                         fg_color=COLOR_DANGER,
                         width=150).pack(side="left", padx=5)
            
            ctk.CTkButton(button_frame, 
                         text="Cerrar", 
                         command=dlg.destroy,
                         width=100).pack(side="right", padx=5)
                        
        except Exception as e:
            messagebox.showerror("Error", f"No se pudieron cargar los usuarios: {e}")
        finally:
            cursor.close()
            conn.close()

    def open_selector_registro(self):
        """Ventana para elegir tipo de registro y abrir el formulario correspondiente"""
        dlg = ctk.CTkToplevel(self)
        dlg.title("Seleccion tipo de registro")
        dlg.geometry("800x500")
        dlg.resizable(True, True)
        dlg.transient(self)
        dlg.grab_set()

        header = ctk.CTkFrame(dlg, fg_color=COLOR_PRIMARY)
        header.pack(fill="x", padx=10, pady=10)
        ctk.CTkLabel(header, text="SELECCIONE TIPO DE REGISTRO", font=ctk.CTkFont(size=18, weight="bold"), text_color=COLOR_LIGHT).pack(pady=10)

        body = ctk.CTkFrame(dlg)
        body.pack(expand=True, fill="both", padx=20, pady=20)

        ctk.CTkButton(body, text="Registro de Usuario (Estudiante)", width=400, height=60,
                      fg_color=COLOR_PRIMARY, font=ctk.CTkFont(size=15, weight="bold"),
                      command=lambda: [dlg.destroy(), self.open_registro_publico()]).pack(pady=15)

        ctk.CTkButton(body, text="Registro Admin/Bibliotecario", width=400, height=60,
                      fg_color=COLOR_SECONDARY, font=ctk.CTkFont(size=15, weight="bold"),
                      command=lambda: [dlg.destroy(), self.open_registrar_usuario()]).pack(pady=15)

        ctk.CTkButton(body, text="Cancelar", width=200, height=45, fg_color=COLOR_DANGER,
                      command=dlg.destroy).pack(pady=20)

# -----------------------------
# Lanzar aplicacion
# -----------------------------

if __name__ == "__main__":
    # Configurar estilo de matplotlib
    plt.style.use('dark_background')
    sns.set_palette("husl")
    
    app = BibliotecaApp()
    app.mainloop()