\# KosManage



\## Deskripsi

KosManage adalah aplikasi berbasis web untuk membantu pengelolaan kos, mulai dari informasi kamar, data penghuni, hingga pencatatan pembayaran.



\## Teknologi

\- Python

\- Flask

\- SQLite

\- HTML, CSS, dan JavaScript

\- Docker dan Docker Compose



\## Fitur Utama

1\. Dashboard informasi kos.

2\. Pengelolaan data kamar.

3\. Pengelolaan data penghuni.

4\. Pencatatan pembayaran kos.

5\. Pengaturan hak akses pengguna.



\## Hak Akses

\- \*\*ADMIN:\*\* Dapat mengelola data aplikasi.

\- \*\*USER:\*\* Hanya dapat melihat data sesuai hak akses.



\## Menjalankan Aplikasi dengan Docker



Pastikan Docker Desktop sudah berjalan.



```powershell

docker compose build

docker compose up -d

```



Buka aplikasi melalui browser:



`http://localhost:5000`



\## Menghentikan Aplikasi



```powershell

docker compose down

```



\## Menjalankan Pengujian



```powershell

.\\.venv\\Scripts\\python.exe -m pytest -v

```



\## Keamanan Aplikasi

\- Autentikasi pengguna.

\- Pembatasan hak akses berdasarkan peran.

\- Password disimpan dalam bentuk hash.

\- Secret disimpan melalui environment variable.

\- Container berjalan menggunakan user non-root.

\- Menggunakan no-new-privileges.

\- Menghapus seluruh Linux capabilities container.



\## Pengujian

Pengujian otomatis menggunakan Pytest. Hasil pengujian terakhir: 14 passed.

