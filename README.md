MusicBridge

Copy music from Windows to Android, without losing your folder structure or getting caught out by long filenames.
(windows default behaviour is to terminate a copy without an error, this software overcomes that issue)

MusicBridge is a lightweight Windows utility that transfers music folders to an Android device over USB using Android Debug Bridge (ADB).
It preserves your folder structure, handles awkward filenames and folder names, and shortens names when necessary to make them compatible with the destination.

Features

Select and transfer multiple music folders in one operation.
Preserve the original folder structure.
Shorten long filenames and folder names to a configurable character limit.
Preserve file extensions when shortening names.
Automatically resolve naming collisions by adding numbers.
Handle filenames and folder names containing spaces and special characters.
Skip files that already exist on the destination device.
Resume interrupted transfers without unnecessarily copying existing files again.
Browse folders on the connected Android device to choose a destination.
Cancel transfers safely.
Generate a CSV transfer report recording copied, skipped and failed files, including scanning warnings.
Handle long Windows source paths.
Original PC files are never modified.

Requirements

Windows 10 or Windows 11.
Python 3 with Tkinter.
Android Debug Bridge (ADB), included in Google's Android SDK Platform Tools.
An Android device connected by a USB data cable.
USB debugging enabled on the Android device.
Getting started
Install Python 3 if it is not already installed. Ensure Tkinter is included.
Download Google's Android SDK Platform Tools.
Extract the Platform Tools package containing ADB.exe to a folder of your choosing.
Enable USB debugging in Android Developer Options on your phone (see online if you do not know how this is done).
Connect your Android device using a USB data cable.
Run the MusicBridge launcher.
If ADB is not detected automatically, browse to `adb.exe` in the Platform Tools folder.
Refresh devices and approve the USB debugging authorisation prompt on your phone.
Add one or more music folders from your PC.
Choose the destination folder on your Android device.
Set your preferred filename/folder character limit and start copying.

Transfer reports

MusicBridge creates a CSV report named:
`MusicBridge-transfer-report.csv`
The report is saved in your Windows user home folder and records the outcome of each attempted file transfer.

Important notes

MusicBridge copies files; it does not move or delete or alter your original files or filenames.
Android USB debugging must remain authorised for transfers to work.
If a transfer is interrupted, reconnect the device and run the transfer again with Skip files already present enabled.
Shortened filenames may differ from their original names. File extensions are preserved.

Licence

MusicBridge is released under the MIT Licence. See the `LICENSE` file for details.
