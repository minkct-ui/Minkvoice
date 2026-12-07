"""Điểm khởi động cho bản đóng gói Windows (PyInstaller)."""
import multiprocessing

from minkvoice.server import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
