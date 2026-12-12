import os
import csv
import shutil
import tempfile
import threading
import subprocess
import queue
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path, PurePosixPath
import shlex
import json
import re

APP_NAME = "MusicBridge"

class MusicBridge(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("MusicBridge")
        self.geometry("820x650")
        self.minsize(720, 560)
        self.events = queue.Queue()
        self.worker = None
        self.cancel_event = threading.Event()
        self.adb_path = tk.StringVar(value=shutil.which("adb") or "")
        self.sources = []
        self.destination = tk.StringVar(value="/sdcard")
        self.max_length = tk.IntVar(value=100)
        self.skip_existing = tk.BooleanVar(value=True)
        self.device_var = tk.StringVar()
        self.device_map = {}
        self.status = tk.StringVar(value="Connect your Android phone by USB, then click Refresh devices.")
        self._build_ui()
        self.after(150, self._poll_events)

    def _build_ui(self):
        pad = {"padx": 10, "pady": 5}
        root = ttk.Frame(self, padding=12)
        root.pack(fill="both", expand=True)

        ttk.Label(root, text="MusicBridge", font=("Segoe UI", 19, "bold")).pack(anchor="w")
        ttk.Label(root, text="Copy music to Android while shortening long destination names — source files stay untouched.",
                  wraplength=760).pack(anchor="w", pady=(0, 12))

        adb_box = ttk.LabelFrame(root, text="1. Android connection", padding=8)
        adb_box.pack(fill="x", **pad)
        ttk.Label(adb_box, text="ADB executable:").grid(row=0, column=0, sticky="w")
        ttk.Entry(adb_box, textvariable=self.adb_path).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(adb_box, text="Browse…", command=self._browse_adb).grid(row=0, column=2)
        ttk.Button(adb_box, text="Refresh devices", command=self.refresh_devices).grid(row=1, column=0, pady=7, sticky="w")
        ttk.Label(adb_box, text="Connected device:").grid(row=1, column=1, sticky="e")
        self.device_combo = ttk.Combobox(adb_box, textvariable=self.device_var, state="readonly", width=38)
        self.device_combo.grid(row=1, column=2, sticky="ew", padx=6)
        adb_box.columnconfigure(1, weight=1)
        adb_box.columnconfigure(2, weight=1)

        source_box = ttk.LabelFrame(root, text="2. Music source and phone destination", padding=8)
        source_box.pack(fill="x", **pad)
        
        ttk.Label(source_box, text="PC music folders:").grid(row=0, column=0, sticky="nw")

        self.source_list = tk.Listbox(
            source_box,
            height=4,
            selectmode=tk.EXTENDED,
            exportselection=False
        )
        self.source_list.grid(row=0, column=1, sticky="ew", padx=6)

        source_buttons = ttk.Frame(source_box)
        source_buttons.grid(row=0, column=2, sticky="n")

        ttk.Button(
            source_buttons,
            text="Add folder…",
            command=self._add_source_folder
        ).pack(fill="x", pady=2)

        ttk.Button(
            source_buttons,
            text="Remove selected",
            command=self._remove_source_folder
        ).pack(fill="x", pady=2)

        ttk.Button(
            source_buttons,
            text="Clear list",
            command=self._clear_source_folders
        ).pack(fill="x", pady=2)

        
        ttk.Label(source_box, text="Phone destination:").grid(row=1, column=0, sticky="w")
        ttk.Entry(source_box, textvariable=self.destination).grid(row=1, column=1, sticky="ew", padx=6)
        ttk.Button(source_box, text="Browse phone…", command=self._browse_phone).grid(row=1, column=2, sticky="w")
        source_box.columnconfigure(1, weight=1)


        opts = ttk.LabelFrame(root, text="3. Copy options", padding=8)
        opts.pack(fill="x", **pad)
        ttk.Label(opts, text="Maximum characters per filename or folder name:").grid(row=0, column=0, sticky="w")
        ttk.Spinbox(opts, from_=32, to=240, increment=1, textvariable=self.max_length, width=8).grid(row=0, column=1, sticky="w", padx=6)
        ttk.Checkbutton(opts, text="Skip files already present on the phone", variable=self.skip_existing).grid(row=1, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Label(opts, text="Extensions are preserved. If shortened names collide, MusicBridge adds a number.",
                  wraplength=740).grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))

        actions = ttk.Frame(root)
        actions.pack(fill="x", **pad)
        self.copy_btn = ttk.Button(actions, text="Start copy", command=self.start_copy)
        self.copy_btn.pack(side="left")
        self.cancel_btn = ttk.Button(actions, text="Cancel", command=self.cancel_copy, state="disabled")
        self.cancel_btn.pack(side="left", padx=8)
        ttk.Button(actions, text="Open transfer report", command=self.open_report).pack(side="right")

        self.progress = ttk.Progressbar(root, mode="determinate")
        self.progress.pack(fill="x", **pad)
        ttk.Label(root, textvariable=self.status, wraplength=760).pack(anchor="w", padx=10, pady=3)

        log_frame = ttk.LabelFrame(root, text="Transfer activity", padding=6)
        log_frame.pack(fill="both", expand=True, **pad)
        self.log = tk.Text(log_frame, height=12, wrap="word", state="disabled", font=("Consolas", 9))
        scroll = ttk.Scrollbar(log_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        self.log.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        ttk.Label(root, text="First use: enable USB debugging on Android and approve this PC when prompted. "
                             "Use a USB data cable, not a charge-only cable.",
                  foreground="#555", wraplength=760).pack(anchor="w", padx=10, pady=(4, 0))

    def _log(self, msg):
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _browse_adb(self):
        p = filedialog.askopenfilename(title="Select adb.exe", filetypes=[("ADB executable", "adb.exe"), ("All files", "*.*")])
        if p:
            self.adb_path.set(p)
    
    def _add_source_folder(self):
        initial_dir = (
            str(Path(self.sources[-1]).parent)
            if self.sources else str(Path.home())
        )

        p = filedialog.askdirectory(
            title="Add a music folder",
            initialdir=initial_dir
        )

        if p:
            p = str(Path(p).resolve())
            if p not in self.sources:
                self.sources.append(p)
                self.source_list.insert(tk.END, p)


    def _remove_source_folder(self):
        selected = list(self.source_list.curselection())
        for index in reversed(selected):
            self.source_list.delete(index)
            del self.sources[index]

    def _clear_source_folders(self):
        self.sources.clear()
        self.source_list.delete(0, tk.END)


    def _adb(self):
        p = self.adb_path.get().strip().strip('"')
        if not p or not Path(p).is_file():
            raise RuntimeError("ADB was not found. Install Android Platform Tools or browse to adb.exe.")
        return p

    def _run(self, args, timeout=30):
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")

    
    def _push_file(self, serial, local, remote_file, timeout=3600, adb=None):
        source_path = str(local)
        temp_path = None

        try:
            # Windows/ADB can fail with long source paths.
            # Use a temporary short path for files approaching MAX_PATH.
            if os.name == "nt" and len(source_path) >= 240:
                fd, temp_path = tempfile.mkstemp(
                    prefix="MusicBridge-",
                    suffix=local.suffix
                )
                os.close(fd)

                extended_source = "\\\\?\\" + os.path.abspath(source_path)
                shutil.copyfile(extended_source, temp_path)
                source_path = temp_path

            return self._run(
                [adb if adb is not None else self._adb(), "-s", serial, "push", source_path, remote_file],
                timeout=timeout
            )

        finally:
            if temp_path and os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass


    def refresh_devices(self):
        try:
            adb = self._adb()
            r = self._run([adb, "devices", "-l"])
            if r.returncode != 0:
                raise RuntimeError(r.stderr.strip() or "ADB could not list devices.")
            devices = []
            for line in r.stdout.splitlines()[1:]:
                parts = line.split()
                if len(parts) >= 2 and parts[1] == "device":
                    serial = parts[0]
                    details = " ".join(parts[2:])
                    label = f"{serial}  {details}".strip()
                    devices.append((label, serial))
            self.device_map = {label: serial for label, serial in devices}
            self.device_combo["values"] = [x[0] for x in devices]
            if devices:
                self.device_var.set(devices[0][0])
                self.status.set(f"Found {len(devices)} authorised Android device(s).")
                self._log("Device ready: " + devices[0][0])
            else:
                self.device_var.set("")
                self.status.set("No authorised device found. Check the cable and approve the USB debugging prompt on the phone.")
                self._log("No authorised device found. 'unauthorized' devices need approval on the phone.")
        except Exception as e:
            messagebox.showerror("ADB connection", str(e))

    def _remote_quote(self, value):
        # Quote one argument for the Android device's shell.
        return "'" + value.replace("'", "'\\''") + "'"

    
    def _remote(self, serial, *args, timeout=60, adb=None):
        command = " ".join(self._remote_quote(str(arg)) for arg in args)
        return self._run(
            [adb if adb is not None else self._adb(), "-s", serial, "shell", command],
            timeout=timeout
        )

    def _browse_phone(self):
        label = self.device_var.get()
        serial = self.device_map.get(label)

        if not serial:
            messagebox.showerror(
                "Android connection",
                "Connect your phone and refresh devices first."
            )
            return

        window = tk.Toplevel(self)
        window.title("Browse Android folders")
        window.geometry("520x440")
        window.transient(self)

        current = tk.StringVar(value="/sdcard")

        ttk.Label(
            window, textvariable=current
        ).pack(anchor="w", padx=12, pady=(12, 6))

        listing = tk.Listbox(window, selectmode=tk.SINGLE)
        listing.pack(fill="both", expand=True, padx=12, pady=6)

        status = tk.StringVar(value="Loading folders…")
        ttk.Label(
            window, textvariable=status
        ).pack(anchor="w", padx=12)

        buttons = ttk.Frame(window)
        buttons.pack(fill="x", padx=12, pady=12)

        def load_folder(path):
            current.set(path)
            listing.delete(0, tk.END)
            status.set("Loading folders…")
            window.update_idletasks()

            try:
                result = self._remote(
                    serial, "ls", "-1p", path, timeout=60
                )

                if result.returncode != 0:
                    raise RuntimeError(
                        result.stderr.strip() or result.stdout.strip()
                    )

                folders = sorted(
                    [
                        item[:-1]
                        for item in result.stdout.splitlines()
                        if item.endswith("/")
                    ],
                    key=str.casefold
                )

                for folder in folders:
                    listing.insert(tk.END, folder)

                status.set(f"{len(folders)} folder(s) found.")

            except Exception as e:
                status.set("Could not read this folder.")
                messagebox.showerror(
                    "Folder browser", str(e), parent=window
                )

        def go_up():
            path = current.get().rstrip("/")

            # Keep the browser within shared internal storage.
            if path in ("", "/sdcard"):
                return

            parent = str(PurePosixPath(path).parent)

            if parent == "/" or parent == ".":
                parent = "/sdcard"

            load_folder(parent)

        def open_selected(event=None):
            selection = listing.curselection()
            if not selection:
                return

            folder = listing.get(selection[0])
            child = current.get().rstrip("/") + "/" + folder
            load_folder(child)

        def select_folder():
            selection = listing.curselection()

            if selection:
                folder = listing.get(selection[0])
                destination = current.get().rstrip("/") + "/" + folder
            else:
                destination = current.get()

            self.destination.set(destination)
            window.destroy()

        ttk.Button(
            buttons, text="Up", command=go_up
        ).pack(side="left")

        ttk.Button(
            buttons, text="Open folder",
            command=open_selected
        ).pack(side="left", padx=6)

        ttk.Button(
            buttons, text="Select this folder",
            command=select_folder
        ).pack(side="right")

        listing.bind("<Double-Button-1>", open_selected)

        load_folder("/sdcard")


    @staticmethod
    def _shorten_component(name, limit):
        if len(name) <= limit:
            return name
        suffix = ""
        stem = name
        # Preserve a conventional extension, including multi-part audio extensions.
        lower = name.lower()
        for ext in (".tar.gz", ".flac", ".mp3", ".m4a", ".mp4", ".aac", ".ogg", ".opus", ".wav", ".wma", ".aiff", ".alac", ".ape", ".wv", ".m3u8", ".m3u", ".cue"):
            if lower.endswith(ext) and len(name) > len(ext):
                suffix = name[-len(ext):]
                stem = name[:-len(ext)]
                break
        if not suffix and "." in name and not name.startswith("."):
            pos = name.rfind(".")
            if len(name) - pos <= 12:
                stem, suffix = name[:pos], name[pos:]
        keep = max(1, limit - len(suffix))
        return stem[:keep].rstrip(" .") + suffix

    def _unique_names(self, names, limit):
        used = set()
        result = {}
        for original in sorted(names, key=lambda x: (x.casefold(), x)):
            candidate = self._shorten_component(original, limit)
            base, ext = os.path.splitext(candidate)
            n = 1
            while candidate.casefold() in used:
                tag = f" ({n})"
                room = max(1, limit - len(ext) - len(tag))
                candidate = base[:room].rstrip(" .") + tag + ext
                n += 1
            used.add(candidate.casefold())
            result[original] = candidate
        return result

    
    def start_copy(self):
        if self.worker and self.worker.is_alive():
            return

        sources = [Path(p) for p in self.sources]

        if not sources:
            messagebox.showerror(
                "Music source",
                "Add at least one music folder before starting."
            )
            return

        invalid = [str(p) for p in sources if not p.is_dir()]
        if invalid:
            messagebox.showerror(
                "Music source",
                "These source folders no longer exist:\n\n" + "\n".join(invalid)
            )
            return

        dest = self.destination.get().strip().rstrip("/")
        if not dest.startswith("/") or dest == "/":
            messagebox.showerror(
                "Phone destination",
                "Enter an Android destination such as /sdcard/Music."
            )
            return

        label = self.device_var.get()
        serial = self.device_map.get(label)
        if not serial:
            messagebox.showerror(
                "Android device",
                "Refresh devices and select your phone first."
            )
            return

        try:
            limit = int(self.max_length.get())
            if not 32 <= limit <= 240:
                raise ValueError()
        except Exception:
            messagebox.showerror(
                "Filename limit",
                "Choose a limit between 32 and 240 characters."
            )
            return

        
        # Capture the ADB path while running on the main UI thread.
        try:
            adb = self._adb()
        except Exception as e:
            messagebox.showerror("ADB error", str(e))
            return

        self.cancel_event.clear()
        self.copy_btn.configure(state="disabled")
        self.cancel_btn.configure(state="normal")
        self.progress["value"] = 0
        self.status.set(f"Preparing {len(sources)} source folder(s)…")

        self.worker = threading.Thread(
            target=self._copy_worker,
            args=(sources, dest, serial, limit, self.skip_existing.get(), adb),
            daemon=True
        )
        self.worker.start()


    def cancel_copy(self):
        self.cancel_event.set()
        self.status.set("Cancellation requested. The current file may finish first.")

    
    def _copy_worker(self, sources, dest, serial, limit, skip_existing, adb):
        report_path = Path.home() / "MusicBridge-transfer-report.csv"
        rows = []


        def save_report():
            with open(report_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(["Source file", "Phone destination", "Result"])
                writer.writerows(rows)


        scan_warnings = []

        def scan_error(error):
            location = str(error.filename) if error.filename else "Unknown folder"
            detail = error.strerror or str(error)
            warning = f"Could not scan {location}: {detail}"

            scan_warnings.append(warning)
            rows.append((location, "", "SCAN WARNING: " + detail))
            self.events.put(("log", "WARNING: " + warning))


        try:
            plans = []
            total = 0

            # Give every selected source folder a unique destination name.
            used_roots = set()
            root_names = []

            for src in sources:
                base_name = src.name or src.drive.rstrip("\\:")
                if not base_name:
                    base_name = "Music"

                candidate = self._shorten_component(base_name, limit)
                n = 1

                while candidate.casefold() in used_roots:
                    tag = f" ({n})"
                    candidate = (
                        base_name[:max(1, limit - len(tag))].rstrip(" .")
                        + tag
                    )
                    n += 1

                used_roots.add(candidate.casefold())
                root_names.append(candidate)

            # Scan every selected source folder.
            for src, root_name in zip(sources, root_names):
                files = []
                dirs = set()

                for current, dirnames, filenames in os.walk(src, onerror=scan_error):
                    if self.cancel_event.is_set():
                        break
                    dirnames.sort(key=str.casefold)
                    filenames.sort(key=str.casefold)

                    rel_dir = Path(current).relative_to(src)

                    for d in dirnames:
                        dirs.add((rel_dir / d).as_posix())

                    for filename in filenames:
                        local = Path(current) / filename
                        if local.is_file():
                            files.append(
                                (local, (rel_dir / filename).as_posix())
                            )

                files.sort(key=lambda x: x[1].casefold())
                total += len(files)

                plans.append({
                    "source": src,
                    "root": root_name,
                    "files": files,
                    "dirs": dirs
                })
                if self.cancel_event.is_set():
                    break

            if self.cancel_event.is_set():
                save_report()
                message = (
                    f"Cancelled during scanning. "
                    f"Found {total} files before cancellation. "
                    f"{len(scan_warnings)} scanning warning(s). "
                    f"Report: {report_path}"
                )
                self.events.put(("done", message, report_path))
                return

            if total == 0:
                save_report()

                message = "No files were found in the selected folders."
                if scan_warnings:
                    message = (
                        f"No accessible files were found. "
                        f"{len(scan_warnings)} scanning warning(s)."
                    )

                self.events.put(("done", message, report_path))
                return

            self.events.put((
                "log",
                f"Found {total} files across {len(sources)} source folders."
            ))

            # Create the phone destination.
            r = self._remote(serial, "mkdir", "-p", dest, timeout=60, adb=adb)
            if r.returncode != 0:
                raise RuntimeError(
                    "Could not create destination folder: "
                    + (r.stderr.strip() or r.stdout.strip())
                )

            index = 0

            # Process each selected source folder independently.
            for plan in plans:
                if self.cancel_event.is_set():
                    break

                src = plan["source"]
                root_name = plan["root"]
                files = plan["files"]
                dirs = plan["dirs"]

                transfer_root = dest + "/" + root_name

                r = self._remote(
                    serial, "mkdir", "-p", transfer_root, timeout=60, adb=adb
                )
                if r.returncode != 0:
                    raise RuntimeError(
                        f"Could not create destination folder {transfer_root}: "
                        + (r.stderr.strip() or r.stdout.strip())
                    )

                # Map folder names, shortening them and resolving collisions.
                folder_map = {}
                children_by_parent = {}

                for rel in dirs:
                    p = PurePosixPath(rel)
                    parent = str(p.parent) if str(p.parent) != "." else ""
                    children_by_parent.setdefault(parent, set()).add(p.name)

                for parent, names in children_by_parent.items():
                    folder_map[parent] = self._unique_names(names, limit)

                def map_dir(rel_dir):
                    if not rel_dir or rel_dir == ".":
                        return ""

                    parts = PurePosixPath(rel_dir).parts
                    out = []
                    original_parent = ""

                    for part in parts:
                        mapped = folder_map.get(
                            original_parent, {}
                        ).get(
                            part, self._shorten_component(part, limit)
                        )
                        out.append(mapped)
                        original_parent = (
                            original_parent + "/" + part
                        ).strip("/")

                    return "/".join(out)

                # Map filenames within each original folder.
                file_names_by_parent = {}

                for _, rel in files:
                    p = PurePosixPath(rel)
                    parent = str(p.parent) if str(p.parent) != "." else ""
                    file_names_by_parent.setdefault(parent, set()).add(p.name)

                file_map = {
                    parent: self._unique_names(names, limit)
                    for parent, names in file_names_by_parent.items()
                }

                # Create all destination subfolders.
                for rel_dir in sorted(
                    dirs, key=lambda x: (x.count("/"), x.casefold())
                ):
                    if self.cancel_event.is_set():
                        break

                    mapped = map_dir(rel_dir)
                    remote_dir = (
                        transfer_root + "/" + mapped
                        if mapped else transfer_root
                    )

                    r = self._remote(
                        serial, "mkdir", "-p", remote_dir, timeout=60, adb=adb
                    )
                    if r.returncode != 0:
                        raise RuntimeError(
                            f"Folder creation failed: {remote_dir} — "
                            + (r.stderr.strip() or r.stdout.strip())
                        )

                # Copy the files in this source folder.
                for local, rel in files:
                    if self.cancel_event.is_set():
                        break

                    index += 1
                    p = PurePosixPath(rel)
                    parent = str(p.parent) if str(p.parent) != "." else ""
                    mapped_parent = map_dir(parent)
                    mapped_name = file_map[parent][p.name]

                    remote_file = (
                        transfer_root
                        + ("/" + mapped_parent if mapped_parent else "")
                        + "/" + mapped_name
                    )

                    outcome = "Copied"

                    try:
                        if skip_existing:
                            check = self._remote(
                                serial, "test", "-e", remote_file, timeout=30, adb=adb
                            )

                            if check.returncode == 0:
                                outcome = "Skipped (already exists)"
                                rows.append((str(local), remote_file, outcome))
                                self.events.put((
                                    "progress", index, total,
                                    f"{index}/{total}: skipped {rel}"
                                ))
                                continue

                        push = self._push_file(
                            serial, local, remote_file, timeout=3600, adb=adb
                        )

                        if push.returncode != 0:
                            outcome = "FAILED: " + (
                                push.stderr.strip() or push.stdout.strip()
                            ).replace("\n", " ")[:500]

                    except Exception as e:
                        outcome = "FAILED: " + str(e)

                    rows.append((str(local), remote_file, outcome))
                    self.events.put((
                        "progress", index, total,
                        f"{index}/{total}: {outcome} — {root_name}/{rel}"
                    ))

            save_report()
          
            file_rows = [
                row for row in rows
                if not row[2].startswith("SCAN WARNING:")
            ]
            warning_count = len(scan_warnings)

            if self.cancel_event.is_set():
                message = (
                    f"Cancelled after {len(file_rows)} of {total} files. "
                    f"{warning_count} scanning warning(s). Report: {report_path}"
                )
            else:
                failed = sum(
                    1 for row in file_rows if row[2].startswith("FAILED")
                )
                message = (
                    f"Finished. {len(file_rows) - failed} successful/skipped; "
                    f"{failed} failed; {warning_count} scanning warning(s). "
                    f"Report: {report_path}"
                )


            self.events.put(("done", message, report_path))

        except Exception as e:
            try:
                save_report()
            except Exception:
                pass
            self.events.put(("error", str(e), report_path))


    def _poll_events(self):
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                if kind == "log":
                    self._log(event[1])
                elif kind == "progress":
                    _, n, total, msg = event
                    self.progress["maximum"] = total
                    self.progress["value"] = n
                    self.status.set(msg)
                    self._log(msg)
                elif kind == "done":
                    _, msg, report = event
                    self.status.set(msg)
                    self._log(msg)
                    self.copy_btn.configure(state="normal")
                    self.cancel_btn.configure(state="disabled")
                elif kind == "error":
                    _, msg, report = event
                    self.status.set("Transfer stopped: " + msg)
                    self._log("ERROR: " + msg)
                    self.copy_btn.configure(state="normal")
                    self.cancel_btn.configure(state="disabled")
                    messagebox.showerror("MusicBridge", msg)
        except queue.Empty:
            pass
        self.after(150, self._poll_events)

    def open_report(self):
        p = Path.home() / "MusicBridge-transfer-report.csv"
        if p.exists():
            os.startfile(str(p))
        else:
            messagebox.showinfo("Transfer report", "No transfer report exists yet.")

if __name__ == "__main__":
    app = MusicBridge()
    app.mainloop()
