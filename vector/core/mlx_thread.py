"""Hearing and voice share one thread, because MLX models must stay on the thread that loaded them."""
from concurrent.futures import ThreadPoolExecutor

mlx_thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mlx")
