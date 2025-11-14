#!/usr/bin/env python3
"""Interactive GUI launcher for the Arby-Cut ImgReader."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np
from PIL import Image, ImageTk

from arby_cut import ImgReader


class ImgReaderApp:
    """Tkinter interface providing image preview and hover-based pixel data."""

    MAX_DISPLAY_WIDTH = 900
    MAX_DISPLAY_HEIGHT = 700
    INTENSITY_MAX_VALUE = 1000.0

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Arby-Cut Img Reader")
        self.root.geometry("1100x840")
        self.root.minsize(760, 640)

        self.reader: ImgReader | None = None
        self.current_filepath: str | None = None
        self.photo_image: ImageTk.PhotoImage | None = None
        self.canvas_image_id: int | None = None
        self.display_scale: float = 1.0
        self.image_size: tuple[int, int] = (0, 0)
        self.data_min: float | None = None
        self.data_max: float | None = None
        self.low_value_var = tk.DoubleVar(value=0.0)
        self.high_value_var = tk.DoubleVar(value=1.0)
        self.low_label_var = tk.StringVar(value="min")
        self.high_label_var = tk.StringVar(value="max")
        self.intensity_mode_var = tk.StringVar(value="linear")
        self._slider_update_in_progress = False

        self.status_var = tk.StringVar(value="No file loaded. Click the button to select an .img file.")
        self.cursor_var = tk.StringVar(value="Hover over the image to inspect pixels.")

        container = ttk.Frame(self.root, padding=18)
        container.pack(expand=True, fill=tk.BOTH)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(2, weight=1)
        container.rowconfigure(6, weight=1)

        header = ttk.Frame(container)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        header.columnconfigure(1, weight=1)

        title = ttk.Label(header, text="Arby-Cut Img Reader", font=("Segoe UI", 18, "bold"))
        title.grid(row=0, column=0, sticky="w")

        open_btn = ttk.Button(header, text="Load .img File", command=self.load_file)
        open_btn.grid(row=0, column=1, sticky="e")

        self.status_label = ttk.Label(container, textvariable=self.status_var, wraplength=900, anchor="w", justify="left")
        self.status_label.grid(row=1, column=0, sticky="ew")

        self.canvas = tk.Canvas(
            container,
            bg="#111111",
            highlightthickness=1,
            highlightbackground="#444444",
            width=self.MAX_DISPLAY_WIDTH,
            height=self.MAX_DISPLAY_HEIGHT,
        )
        self.canvas.grid(row=2, column=0, sticky="nsew", pady=(10, 8))
        self.canvas.bind("<Motion>", self.on_canvas_motion)
        self.canvas.bind("<Leave>", lambda _evt: self.cursor_var.set("Hover over the image to inspect pixels."))

        intensity_frame = ttk.LabelFrame(container, text="Intensity Scaling")
        intensity_frame.grid(row=3, column=0, sticky="ew", pady=(0, 10))

        sliders = ttk.Frame(intensity_frame)
        sliders.pack(fill=tk.X, pady=(4, 6))

        low_row = ttk.Frame(sliders)
        low_row.pack(fill=tk.X, pady=2)
        ttk.Label(low_row, text="Min value:").pack(side=tk.LEFT)
        self.low_scale = ttk.Scale(
            low_row,
            from_=0.0,
            to=1.0,
            variable=self.low_value_var,
            command=self.on_low_slider_change,
            state="disabled",
        )
        self.low_scale.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8)
        self.low_entry = ttk.Entry(low_row, textvariable=self.low_value_var, width=10, justify="right")
        self.low_entry.pack(side=tk.LEFT, padx=(0, 8))
        self.low_entry.bind("<Return>", self.on_low_entry_commit)
        self.low_entry.bind("<FocusOut>", self.on_low_entry_commit)
        ttk.Label(low_row, textvariable=self.low_label_var, width=18).pack(side=tk.LEFT)

        high_row = ttk.Frame(sliders)
        high_row.pack(fill=tk.X, pady=2)
        ttk.Label(high_row, text="Max value:").pack(side=tk.LEFT)
        self.high_scale = ttk.Scale(
            high_row,
            from_=0.0,
            to=1.0,
            variable=self.high_value_var,
            command=self.on_high_slider_change,
            state="disabled",
        )
        self.high_scale.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8)
        self.high_entry = ttk.Entry(high_row, textvariable=self.high_value_var, width=10, justify="right")
        self.high_entry.pack(side=tk.LEFT, padx=(0, 8))
        self.high_entry.bind("<Return>", self.on_high_entry_commit)
        self.high_entry.bind("<FocusOut>", self.on_high_entry_commit)
        ttk.Label(high_row, textvariable=self.high_label_var, width=18).pack(side=tk.LEFT)

        mode_frame = ttk.Frame(intensity_frame)
        mode_frame.pack(anchor=tk.W, pady=(4, 2))
        ttk.Label(mode_frame, text="Scale:").pack(side=tk.LEFT, padx=(0, 6))
        ttk.Radiobutton(
            mode_frame,
            text="Linear",
            value="linear",
            variable=self.intensity_mode_var,
            command=self.on_intensity_mode_change,
        ).pack(side=tk.LEFT)
        ttk.Radiobutton(
            mode_frame,
            text="Log",
            value="log",
            variable=self.intensity_mode_var,
            command=self.on_intensity_mode_change,
        ).pack(side=tk.LEFT, padx=(6, 0))

        info_frame = ttk.Frame(container)
        info_frame.grid(row=4, column=0, sticky="ew", pady=(0, 8))
        self.cursor_label = ttk.Label(info_frame, textvariable=self.cursor_var, font=("Consolas", 11))
        self.cursor_label.pack(anchor="w")

        ttk.Separator(container, orient=tk.HORIZONTAL).grid(row=5, column=0, sticky="ew", pady=6)

        self.details = tk.Text(
            container,
            height=10,
            wrap=tk.WORD,
            state="disabled",
            font=("Consolas", 10),
        )
        self.details.grid(row=6, column=0, sticky="nsew")

        self._set_details("Load an image to see metadata, statistics, and interactively inspect pixels.")

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def load_file(self) -> None:
        """Open a file dialog and load the selected .img file."""
        filepath = filedialog.askopenfilename(
            title="Select .img file",
            filetypes=[("IMG files", "*.img"), ("All files", "*")]
        )
        if not filepath:
            return

        try:
            if self.reader:
                self.reader.close()
            self.reader = ImgReader(filepath)
            self.current_filepath = filepath
            data = self.reader.get_data()
            height, width = data.shape
            self.status_var.set(
                f"Loaded file: {os.path.basename(filepath)} | Dimensions: {width} x {height} (width x height)"
            )
            self._configure_intensity_controls(data)
            self._update_canvas(data)
            self.show_file_summary()
        except Exception as exc:
            messagebox.showerror("Failed to load image", str(exc))
            if self.reader:
                self.reader.close()
                self.reader = None
            self.current_filepath = None
            self._set_details("Unable to load file. Please select another .img file.")

    def on_close(self) -> None:
        """Cleanup and close the application."""
        if self.reader:
            self.reader.close()
            self.reader = None
        self.root.destroy()

    def show_file_summary(self) -> None:
        """Populate the details panel with quick stats and header info."""
        if not self.reader:
            self._set_details("Reader not initialized.")
            return

        try:
            data = self.reader.get_data()
            height, width = data.shape
            stats = {
                "min": float(data.min()),
                "max": float(data.max()),
                "mean": float(data.mean()),
            }
            center_value = float(data[height // 2, width // 2])
            header = self.reader.get_header()
        except Exception as exc:
            self._set_details(f"Unable to compute summary: {exc}")
            return

        header_lines = []
        if header:
            for key in list(header.keys())[:8]:
                value = header[key]
                header_lines.append(f"  {key}: {value}")
        else:
            header_lines.append("  <no metadata in header>")

        filepath_display = self.current_filepath or "<unknown file>"

        summary = (
            f"File: {filepath_display}\n"
            f"Shape: {width} x {height} (width x height)\n"
            f"Pixel stats (all values inclusive):\n"
            f"  min: {stats['min']:.3f}\n"
            f"  max: {stats['max']:.3f}\n"
            f"  mean: {stats['mean']:.3f}\n"
            f"  center pixel value: {center_value:.3f}\n\n"
            f"Header preview (first {len(header_lines)} entries):\n"
            + "\n".join(header_lines)
        )

        self._set_details(summary)

    def _set_details(self, text: str) -> None:
        """Utility to update the read-only details Text widget."""
        self.details.configure(state="normal")
        self.details.delete("1.0", tk.END)
        self.details.insert(tk.END, text)
        self.details.configure(state="disabled")

    def _update_canvas(self, data: np.ndarray) -> None:
        """Render the image data onto the Tkinter canvas."""
        if data.size == 0:
            self.canvas.delete("all")
            self.photo_image = None
            self.image_size = (0, 0)
            self.display_scale = 1.0
            return

        normalized, low_value, high_value = self._normalize_image(
            data,
            self.low_value_var.get(),
            self.high_value_var.get(),
            self.intensity_mode_var.get(),
        )
        self.low_value_var.set(low_value)
        self.high_value_var.set(high_value)
        self._update_intensity_labels(low_value, high_value)
        height, width = normalized.shape
        scale = min(
            self.MAX_DISPLAY_WIDTH / width,
            self.MAX_DISPLAY_HEIGHT / height,
            1.0,
        )
        display_width = max(1, int(width * scale))
        display_height = max(1, int(height * scale))

        image = Image.fromarray(normalized, mode="L")
        if scale != 1.0:
            image = image.resize((display_width, display_height), Image.Resampling.BILINEAR)

        photo = ImageTk.PhotoImage(image)
        self.canvas.configure(width=display_width, height=display_height)
        self.canvas.delete("all")
        self.canvas_image_id = self.canvas.create_image(0, 0, anchor="nw", image=photo)
        self.photo_image = photo  # Keep reference to avoid GC
        self.image_size = (width, height)
        self.display_scale = scale if scale > 0 else 1.0

    def _configure_intensity_controls(self, data: np.ndarray) -> None:
        finite_mask = np.isfinite(data)
        finite_data = data[finite_mask]
        if finite_data.size == 0:
            data_min = 0.0
            data_max = 1.0
            auto_low = 0.0
            auto_high = 1.0
        else:
            data_min = float(finite_data.min())
            data_max = float(finite_data.max())
            if data_min == data_max:
                data_max = data_min + 1.0
            auto_low = data_min
            auto_high = min(data_max, self.INTENSITY_MAX_VALUE)

        slider_max = self.INTENSITY_MAX_VALUE
        if data_min >= slider_max:
            slider_max = data_min + 1.0
        slider_min = min(data_min, slider_max - 1e-6)

        auto_low = max(data_min, min(auto_low, data_max - 1e-6))
        auto_high = max(auto_low + 1e-6, min(auto_high, data_max))

        self.data_min = data_min
        self.data_max = data_max

        for scale in (self.low_scale, self.high_scale):
            scale.configure(from_=slider_min, to=slider_max)
            scale.state(["!disabled"])

        self._slider_update_in_progress = True
        self.low_value_var.set(auto_low)
        self.high_value_var.set(auto_high)
        self._slider_update_in_progress = False

    def on_canvas_motion(self, event: tk.Event) -> None:
        """Handle mouse movement over the canvas to show pixel info."""
        if not self.reader or self.reader.data is None:
            self.cursor_var.set("Load an image to inspect pixels.")
            return

        width, height = self.image_size
        if width == 0 or height == 0:
            return

        scale = self.display_scale if self.display_scale else 1.0
        x = int(event.x / scale)
        y = int(event.y / scale)

        if not (0 <= x < width and 0 <= y < height):
            self.cursor_var.set("Outside image bounds.")
            return

        try:
            pixel_value = self.reader.get_pixel_value(x, y)
            coords = self.reader.get_external_coordinates(x, y)
        except Exception as exc:
            self.cursor_var.set(f"Error reading pixel: {exc}")
            return

        self.cursor_var.set(
            "x={x}, y={y} | H={H:.3f}, K={K:.3f}, L={L:.3f} | value={val:.3f}".format(
                x=x,
                y=y,
                H=coords.get("H", 0.0),
                K=coords.get("K", 0.0),
                L=coords.get("L", 0.0),
                val=pixel_value,
            )
        )

    def _refresh_canvas(self) -> None:
        if not self.reader:
            return
        try:
            data = self.reader.get_data()
        except Exception:
            return
        self._update_canvas(data)

    def on_low_slider_change(self, value: str) -> None:
        if self._slider_update_in_progress:
            return
        self._slider_update_in_progress = True
        try:
            val = float(value)
        except ValueError:
            val = self.low_value_var.get()
        high = self.high_value_var.get()
        if val >= high:
            val = high - 1e-6
        if self.data_min is not None and self.data_max is not None:
            val = max(self.data_min, min(val, self.data_max))
        self.low_value_var.set(val)
        self._slider_update_in_progress = False
        self._refresh_canvas()

    def on_high_slider_change(self, value: str) -> None:
        if self._slider_update_in_progress:
            return
        self._slider_update_in_progress = True
        try:
            val = float(value)
        except ValueError:
            val = self.high_value_var.get()
        low = self.low_value_var.get()
        if val <= low:
            val = low + 1e-6
        if self.data_min is not None and self.data_max is not None:
            val = max(self.data_min, min(val, self.data_max))
        self.high_value_var.set(val)
        self._slider_update_in_progress = False
        self._refresh_canvas()

    def on_intensity_mode_change(self) -> None:
        self._refresh_canvas()

    def on_low_entry_commit(self, _event: tk.Event | None = None) -> None:
        self._handle_entry_submission(is_low=True)

    def on_high_entry_commit(self, _event: tk.Event | None = None) -> None:
        self._handle_entry_submission(is_low=False)

    def _handle_entry_submission(self, *, is_low: bool) -> None:
        entry = self.low_entry if is_low else self.high_entry
        var = self.low_value_var if is_low else self.high_value_var
        try:
            value = float(entry.get().strip())
        except ValueError:
            var.set(var.get())
            return
        if is_low:
            self.on_low_slider_change(str(value))
        else:
            self.on_high_slider_change(str(value))

    def _update_intensity_labels(self, low_value: float, high_value: float) -> None:
        self.low_label_var.set(f"{low_value:.3g}")
        self.high_label_var.set(f"{high_value:.3g}")

    @staticmethod
    def _normalize_image(
        data: np.ndarray,
        low_value: float,
        high_value: float,
        mode: str,
    ) -> tuple[np.ndarray, float, float]:
        """Normalize raw data to 8-bit grayscale using explicit thresholds."""
        finite_mask = np.isfinite(data)
        if not finite_mask.any():
            return np.zeros_like(data, dtype=np.uint8), 0.0, 0.0

        finite_data = data[finite_mask].astype(np.float64, copy=False)
        data_min = float(finite_data.min())
        data_max = float(finite_data.max())
        clamped_low = max(data_min, min(low_value, data_max))
        clamped_high = max(clamped_low + 1e-6, min(high_value, data_max))

        if clamped_high == clamped_low:
            normalized = np.zeros_like(data, dtype=np.float32)
        else:
            normalized = (data - clamped_low) / (clamped_high - clamped_low)

        normalized = np.clip(normalized, 0.0, 1.0)
        if mode == "log":
            normalized = np.log10(1.0 + 9.0 * normalized) / np.log10(10.0)
        normalized[~finite_mask] = 0.0
        return (normalized * 255).astype(np.uint8), clamped_low, clamped_high


def main() -> None:
    """Entrypoint that launches the Tkinter application."""
    root = tk.Tk()
    app = ImgReaderApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
