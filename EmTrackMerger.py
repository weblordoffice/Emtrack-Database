# Script to automate merger. Uses the gui to tell progress. Requires no input.

from DatabaseManager import App
import tkinter as tk
import getDataToMap
import applyBasicMap



getDataToMap.getDataTopMap()
applyBasicMap.applyBasicMap()

root = tk.Tk()
root.wm_title('Database Manager')
root.resizable(width=False, height=False)
root.config()
app = App(root)
app.EmTrack_database_merger()
