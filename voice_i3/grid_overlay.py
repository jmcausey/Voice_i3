"""Optional Tkinter fullscreen numbered pointer grid."""
import sys
import tkinter as tk


def main():
    size = max(2, min(9, int(sys.argv[1]) if len(sys.argv) > 1 else 3))
    root = tk.Tk()
    root.attributes("-fullscreen", True)
    root.attributes("-topmost", True)
    root.attributes("-alpha", 0.32)
    root.configure(bg="black")
    root.overrideredirect(True)
    canvas = tk.Canvas(root, bg="black", highlightthickness=0)
    canvas.pack(fill="both", expand=True)

    def draw(event=None):
        canvas.delete("all")
        w, h = root.winfo_width(), root.winfo_height()
        for col in range(1, size):
            x = col * w / size
            canvas.create_line(x, 0, x, h, fill="#ffffff", width=3)
        for row in range(1, size):
            y = row * h / size
            canvas.create_line(0, y, w, y, fill="#ffffff", width=3)
        for row in range(size):
            for col in range(size):
                n = row * size + col + 1
                x = (col + 0.5) * w / size
                y = (row + 0.5) * h / size
                canvas.create_oval(x-28, y-28, x+28, y+28,
                                   fill="#111111", outline="white", width=2)
                canvas.create_text(x, y, text=str(n), fill="white",
                                   font=("Sans", max(18, int(min(w, h)/24)), "bold"))
        canvas.create_text(w/2, 35, text="VOICE GRID — say a number",
                           fill="white", font=("Sans", 18, "bold"))

    root.bind("<Configure>", draw)
    root.after(150, draw)
    root.mainloop()


if __name__ == "__main__":
    main()
