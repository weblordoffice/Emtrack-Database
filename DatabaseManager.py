# Database Manager.py
# GUI Interface for AccessToCSV

# Imports
import tkinter as tk
from tkinter import filedialog, messagebox
import os
import threading
import time
from AccessToCSV import AccessToCSV


class App:
    """
    Primary class for the interface.
    """
    def __init__(self, master):
        """
        Constructor for the GUI.

        :param master: Master window, created in main.
        """
        self.master = master

        self.files = []
        self.tables = []
        self.table = ''
        self.columns = []

        self.file_entry_value = tk.StringVar(self.master, 'Select file(s)...')
        self.database_entry_value = tk.StringVar(self.master, 'Local.sqlite')

        self.file_entry = tk.Entry(self.master, textvariable=self.file_entry_value, width=75, state='disabled',
                                   disabledbackground='white', disabledforeground='black')
        self.file_button = tk.Button(self.master, text='Select File(s)...', command=self.file_select)
        self.database_entry = tk.Entry(self.master, textvariable=self.database_entry_value, state='disabled')
        self.database_button = tk.Button(self.master, text='Select Database...', command=self.database_select,
                                         state='disabled')
        self.add_to_database_button = tk.Button(self.master, text='Add file(s) to Database',
                                                command=self.add_to_database, height=20)
        self.full_to_csv_button = tk.Button(self.master, text='Export .csv (Full File)', command=self.full_to_csv)
        self.table_to_csv_button = tk.Button(self.master, text='Export .csv (Single Table)', command=self.table_to_csv)
        self.local_to_azure_button = tk.Button(self.master, text='Send Local to Azure', command=self.local_to_azure,
                                               height=4)

        self.file_entry.grid(row=0, column=0, columnspan=4, sticky='nsew', padx=4, pady=4)
        self.file_button.grid(row=1, column=1, columnspan=2, sticky='nsew', padx=4)
        self.database_entry.grid(row=2, column=0, columnspan=4, sticky='nsew', padx=4, pady=4)
        self.database_button.grid(row=3, column=1, columnspan=2, sticky='nsew', padx=4)
        self.add_to_database_button.grid(row=4, column=2, rowspan=2, columnspan=2, sticky='nsew', padx=4, pady=4)
        self.full_to_csv_button.grid(row=4, column=0, columnspan=2, sticky='nsew', padx=4, pady=4)
        self.table_to_csv_button.grid(row=5, column=0, columnspan=2, sticky='nsew', padx=4, pady=4)
        self.local_to_azure_button.grid(row=6, column=0, columnspan=4, sticky='nsew', padx=4, pady=4)

    def file_select(self):
        """
        Opens a file selection dialogue to find database(s) to dump.

        :return: None.
        """
        self.files = filedialog.askopenfilenames(filetypes=(('Access databases', '*.mdb'), ('All files', '*.*')))
        self.file_entry_value.set(str([os.path.basename(x) for x in self.files])[1:-1].replace('\'', ''))
        if self.file_entry_value.get() == '':
            self.file_entry_value.set('Select file(s)...')

    def database_select(self):
        """
        Opens a dile selection dialogue to find the database to dump to.

        :return: None.
        """
        destination = filedialog.askopenfilename(filetypes=(('SQLite Databases', '*.sqlite'), ('All files', '*.*')))
        self.database_entry_value.set(destination)
        if self.database_entry_value.get() == '':
            self.database_entry_value.set('Enter or select a destination database...')

    def add_to_database(self):
        """
        Button callback to dump selected database to selected destination database.

        :return: None.
        """
        try:
            if self.database_entry_value.get()[-7:] == '.sqlite':
                db = self.database_entry_value.get()
            else:
                raise ValueError('Invalid database.')

            select_tables = messagebox.askquestion('Tables?', 'Specify Tables to be added?')
            for mdb in range(len(self.files)):
                atc = AccessToCSV(self.files[mdb])
                if select_tables == 'yes':
                    table_list = atc.get_table_list()
                    popup = TablePopup(self, table_list)
                    self.master.wait_window(popup.popup)
                    status = tk.Label(self.master,
                                      text='Dumping ' + os.path.basename(self.files[mdb]) + ' to database ' +
                                           os.path.basename(db) + ' ...    ' + '0.00%',
                                      font=('serif', 15), borderwidth=5, relief='raised', bg='white', width=39,
                                      height=3, wraplength=400, justify='left')
                    status.grid(row=0, column=0, rowspan=7, columnspan=4, sticky='nsew')

                    self.master.update()
                    work = threading.Thread(target=atc.add_database_to_local, args=(db, self.tables,))
                    work.start()
                    while work.is_alive():
                        status.config(text='Dumping ' + os.path.basename(self.files[mdb]) + ' to database ' +
                                           os.path.basename(db) + ' ...    ' + '{0:.2f}%'.format(atc.progress * 100))
                        self.master.update()

                    status.destroy()
                else:
                    status = tk.Label(self.master,
                                      text='Dumping ' + os.path.basename(self.files[mdb]) + ' to database ' +
                                           os.path.basename(db) + ' ...',
                                      font=('serif', 15), borderwidth=5, relief='raised', bg='white', width=39,
                                      height=3, wraplength=400, justify='left')
                    status.grid(row=0, column=0, rowspan=7, columnspan=4, sticky='nsew')
                    self.master.update()
                    work = threading.Thread(target=atc.add_database_to_local, args=(db,))
                    work.start()
                    while work.is_alive():
                        status.config(text='Dumping ' + os.path.basename(self.files[mdb]) + ' to database ' +
                                           os.path.basename(db) + ' ...    ' + '{0:.2f}%'.format(atc.progress * 100))
                        self.master.update()

                    status.destroy()

        except Exception as e:
            print(str(e))

    def full_to_csv(self):
        """
        Button callback to dump selected database to csv.

        :return: None.
        """
        select_tables = messagebox.askquestion('Tables?', 'Specify Tables to be added?')
        for mdb in range(len(self.files)):
            atc = AccessToCSV(self.files[mdb])
            if select_tables == 'yes':
                table_list = atc.get_table_list()
                popup = TablePopup(self, table_list)
                self.master.wait_window(popup.popup)
                status = tk.Label(self.master,
                                  text='Dumping ' + os.path.basename(self.files[mdb]) + ' to csv...',
                                  font=('serif', 15), borderwidth=5, relief='raised', bg='white', width=39, height=3,
                                  wraplength=400, justify='left')
                status.grid(row=0, column=0, rowspan=7, columnspan=4, sticky='nsew')
                self.master.update()
                work = threading.Thread(target=atc.dump_database_to_csv, args=(self.tables,))
                work.start()
                while work.is_alive():
                    status.config(text='Dumping ' + os.path.basename(self.files[mdb]) + ' to csv...    ' +
                                       '{0:.2f}%'.format(atc.progress * 100))
                    self.master.update()

                status.destroy()
            else:
                status = tk.Label(self.master,
                                  text='Dumping ' + os.path.basename(self.files[mdb]) + ' to csv...    ' + '0.00%',
                                  font=('serif', 15), borderwidth=5, relief='raised', bg='white', width=39, height=3,
                                  wraplength=400, justify='left')
                status.grid(row=0, column=0, rowspan=7, columnspan=4, sticky='nsew')
                self.master.update()
                work = threading.Thread(target=atc.dump_database_to_csv, args=())
                work.start()
                while work.is_alive():
                    status.config(text='Dumping ' + os.path.basename(self.files[mdb]) + ' to csv...    ' +
                                       '{0:.2f}%'.format(atc.progress * 100))
                    self.master.update()

                status.destroy()

    def table_to_csv(self):
        """
        Button callback to dump a specific table from the selected table to csv.

        :return: None.
        """
        for mdb in range(len(self.files)):
            atc = AccessToCSV(self.files[mdb])
            table_list = atc.get_table_list()
            popup = ColumnPopup(self, table_list, atc)
            self.master.wait_window(popup.popup)
            status = tk.Label(self.master,
                              text='Dumping ' + os.path.basename(self.files[mdb]) + ' to csv...',
                              font=('serif', 15), borderwidth=5, relief='raised', bg='white', width=39, height=3)
            status.grid(row=0, column=0, rowspan=7, columnspan=4, sticky='nsew')
            self.master.update()
            atc.dump_table_to_csv(self.table, self.columns)
            status.destroy()

    def local_to_azure(self):
        local = filedialog.askopenfilename(filetypes=(('SQLite Databases', '*.sqlite'), ('All files', '*.*')))
        status = tk.Label(self.master,
                          text='Dumping ' + os.path.basename(local) + ' to Azure...    ' + '0.00%',
                          font=('serif', 15), borderwidth=5, relief='raised', bg='white', width=39, height=3,
                          wraplength=400, justify='left')
        status.grid(row=0, column=0, rowspan=7, columnspan=4, sticky='nsew')
        self.master.update()
        atc = AccessToCSV()
        work = threading.Thread(target=atc.add_local_to_azure, args=(local,))
        work.start()
        while work.is_alive():
            status.config(text='Dumping ' + os.path.basename(local) + ' to Azure...    ' +
                               '{0:.2f}%'.format(atc.progress * 100))
            self.master.update()

        status.destroy()

    def EmTrack_database_merger(self):
        db = os.path.join(os.getcwd(), 'Local.sqlite')
        completed_dir = os.path.join(os.getcwd(), 'CompletedDatabases')
        failed_dir = os.path.join(os.getcwd(), 'FailedDatabases')
        self.files = os.listdir(os.path.join(os.getcwd(), 'Databases'))
        self.files = [os.path.join(os.path.join(os.getcwd(), 'Databases'),
                                   x) for x in self.files if x[-4:] == '.mdb']
        try:
            for mdb in range(len(self.files)):
                try:
                    try:
                        os.remove(db)
                    except Exception as e:
                        pass

                    start = time.time()
                    atc = AccessToCSV(self.files[mdb])
                    status = tk.Label(self.master,
                                      text='Dumping ' + os.path.basename(self.files[mdb]) + ' to database ' +
                                           os.path.basename(db) + ' ...',
                                      font=('serif', 15), borderwidth=5, relief='raised', bg='white', width=39,
                                      height=3, wraplength=400, justify='left')
                    status.grid(row=0, column=0, rowspan=7, columnspan=4, sticky='nsew')
                    self.master.update()
                    work = threading.Thread(target=atc.add_old_em_to_local, args=(db,))
                    work.start()
                    while work.is_alive():
                        status.config(text='Dumping ' + os.path.basename(self.files[mdb]) + ' to database ' +
                                           os.path.basename(db) + ' ...    ' + '{0:.2f}%'.format(atc.progress * 100))
                        self.master.update()

                    status.destroy()

                    local = os.path.join(os.getcwd(), 'Local.sqlite')
                    # status = tk.Label(self.master,
                    #                   text='Dumping ' + os.path.basename(self.files[mdb]) + ' to Azure...    ' + '0.00%',
                    #                   font=('serif', 15), borderwidth=5, relief='raised', bg='white', width=39, height=3,
                    #                   wraplength=400, justify='left')
                    # status.grid(row=0, column=0, rowspan=7, columnspan=4, sticky='nsew')
                    # self.master.update()
                    # atc = AccessToCSV()
                    # work = threading.Thread(target=atc.old_em_to_new_azure, args=(local,))
                    # work.start()
                    # while work.is_alive():
                    #     status.config(text='Dumping ' + os.path.basename(self.files[mdb]) + ' to Azure...    ' +
                    #                        '{0:.2f}%'.format(atc.progress * 100))
                    #     self.master.update()
                    #
                    # status.destroy()

                    print('Completed ' + os.path.basename(self.files[mdb]) + ' in ' + str(time.time() - start))
                    print('Progress: ' + str(((mdb+1)/len(self.files))*100) + '%')
                    print('')
                    #os.rename(self.files[mdb], os.path.join(completed_dir, os.path.basename(self.files[mdb])))

                except Exception as e:
                    print('Failed ' + os.path.basename(self.files[mdb]) + ' in ' + str(time.time() - start))
                    print('Progress: ' + str(((mdb+1)/len(self.files))*100) + '%')
                    os.rename(self.files[mdb], os.path.join(failed_dir, os.path.basename(self.files[mdb])))

        except Exception as e:
            print(str(e))


class TablePopup:
    """
    Helper class for the GUI. Used to select tables to be dumped.
    """
    def __init__(self, parent, table_list):
        """
        Constructor for the popup.

        :param parent: Parent class, always App in this usage.
        :param table_list: List of tables in the database.
        """
        self.parent = parent
        self.master = self.parent.master
        self.popup = tk.Toplevel(self.master)
        self.table_list = table_list
        self.table_list_checks = []
        self.table_list_boolean = [tk.BooleanVar(self.popup, True) for i in range(len(self.table_list))]
        self.canvas = tk.Canvas(self.popup, borderwidth=0, width=650, height=800)
        self.frame = tk.Frame(self.canvas)
        self.vsb = tk.Scrollbar(self.popup, orient='vertical', command=self.canvas.yview)
        self.canvas.config(yscrollcommand=self.vsb.set)
        self.vsb.pack(side='right', fill='y')
        self.canvas.pack(side='left', fil='both', expand=True)
        self.canvas.create_window((4, 4), window=self.frame, anchor='nw')
        self.frame.bind("<Configure>", lambda event, canvas=self.canvas: self.on_frame_configure(self.canvas))
        self.popup.wm_title('Select Tables')
        i = 0
        for i in range(len(self.table_list)):
            self.table_list_checks.append(tk.Checkbutton(self.frame, text=self.table_list[i],
                                                         variable=self.table_list_boolean[i], anchor='w'))
            self.table_list_checks[i].grid(row=i // 3, column=i % 3, sticky='w')

        self.select_all_button = tk.Button(self.frame, text='Select All', command=self.select_all)
        self.select_all_button.grid(row=i//3 + 1, column=0, sticky='nsew')
        self.select_none_button = tk.Button(self.frame, text='Select None', command=self.select_none)
        self.select_none_button.grid(row=i // 3 + 1, column=2, sticky='nsew')
        self.confirm_button = tk.Button(self.frame, text='Confirm Selection', command=self.confirm_database_tables)
        self.confirm_button.grid(row=i // 3 + 2, column=0, columnspan=3, sticky='nsew')

    def confirm_database_tables(self):
        """
        Button callback to confirm selection and destroy the popup.

        :return: None.
        """
        self.parent.tables = [self.table_list[x] for x in range(len(self.table_list)) if
                              self.table_list_boolean[x].get()]
        self.popup.destroy()

    @staticmethod
    def on_frame_configure(canvas):
        """
        Helper function for the scroll bar.

        :param canvas: Canvas the scroll bar works on.
        :return: None.
        """
        canvas.configure(scrollregion=canvas.bbox("all"))

    def select_all(self):
        """
        Button callback. Selects all check boxes.

        :return: None.
        """
        for i in self.table_list_boolean:
            i.set(True)

    def select_none(self):
        """
        Button callback. Deselects all of the check boxes.

        :return:
        """
        for i in self.table_list_boolean:
            i.set(False)


class ColumnPopup:
    """
    Helper class for the GUI. Used to select table and columns to be dumped.
    """
    def __init__(self, parent, table_list, atc):
        """
        Constructor for the popup.

        :param parent: Parent class. Always App in our usage.
        :param table_list: List of tables in the database.
        :param atc: AccessToCSV object.
        """
        self.parent = parent
        self.atc = atc
        self.master = self.parent.master
        self.popup = tk.Toplevel(self.master)
        self.table_list = table_list
        self.table = tk.StringVar(self.popup, self.table_list[0])
        self.table.trace('w', self.populate_columns)
        self.column_list = self.atc.generate_column_list(self.table.get())
        self.column_list_checks = []
        self.column_list_boolean = [tk.BooleanVar(self.popup, True) for i in range(len(self.column_list))]
        self.canvas = tk.Canvas(self.popup, borderwidth=0, width=400, height=400)
        self.frame = tk.Frame(self.canvas)
        self.vsb = tk.Scrollbar(self.popup, orient='vertical', command=self.canvas.yview)
        self.canvas.config(yscrollcommand=self.vsb.set)
        self.vsb.pack(side='right', fill='y')
        self.canvas.pack(side='left', fil='both', expand=True)
        self.canvas.create_window((4, 4), window=self.frame, anchor='nw')
        self.frame.bind("<Configure>", lambda event, canvas=self.canvas: self.on_frame_configure(self.canvas))
        self.popup.wm_title('Select Table and Columns')
        self.table_menu = tk.OptionMenu(self.frame, self.table, *self.table_list)
        self.table_menu.grid(row=0, column=0, columnspan=3, sticky='nsew')
        i = 0
        for i in range(len(self.column_list)):
            self.column_list_checks.append(tk.Checkbutton(self.frame, text=self.column_list[i],
                                                          variable=self.column_list_boolean[i], anchor='w'))
            self.column_list_checks[i].grid(row=i // 3 + 1, column=i % 3, sticky='w')

        self.select_all_button = tk.Button(self.frame, text='Select All', command=self.select_all)
        self.select_all_button.grid(row=i//3 + 2, column=0, sticky='nsew')
        self.select_none_button = tk.Button(self.frame, text='Select None', command=self.select_none)
        self.select_none_button.grid(row=i // 3 + 2, column=2, sticky='nsew')
        self.confirm_button = tk.Button(self.frame, text='Confirm Selection', command=self.confirm_database_tables)
        self.confirm_button.grid(row=i // 3 + 3, column=0, columnspan=3, sticky='nsew')

    def populate_columns(self, *args):
        """
        Trace function. Updates the list of columns when a new table is selected.

        :param args: Not used.
        :return: None.
        """
        for widget in self.frame.winfo_children():
            widget.destroy()

        self.column_list = self.atc.generate_column_list(self.table.get())
        self.column_list_checks = []
        self.column_list_boolean = [tk.BooleanVar(self.popup, True) for i in range(len(self.column_list))]
        self.popup.wm_title('Select Table and Columns')
        self.table_menu = tk.OptionMenu(self.frame, self.table, *self.table_list)
        self.table_menu.grid(row=0, column=0, columnspan=3, sticky='nsew')
        i = 0
        for i in range(len(self.column_list)):
            self.column_list_checks.append(
                tk.Checkbutton(self.frame, text=self.column_list[i], variable=self.column_list_boolean[i],
                               anchor='w'))
            self.column_list_checks[i].grid(row=i // 3 + 1, column=i % 3, sticky='w')

        self.select_all_button = tk.Button(self.frame, text='Select All', command=self.select_all)
        self.select_all_button.grid(row=i // 3 + 2, column=0, sticky='nsew')
        self.select_none_button = tk.Button(self.frame, text='Select None', command=self.select_none)
        self.select_none_button.grid(row=i // 3 + 2, column=2, sticky='nsew')
        self.confirm_button = tk.Button(self.frame, text='Confirm Selection', command=self.confirm_database_tables)
        self.confirm_button.grid(row=i // 3 + 3, column=0, columnspan=3, sticky='nsew')

    def confirm_database_tables(self):
        """
        Button callback. Confirms selections and closes the popup.

        :return: None.
        """
        self.parent.columns = [self.column_list[x] for x in range(len(self.column_list)) if
                               self.column_list_boolean[x].get()]
        self.parent.table = self.table.get()
        self.popup.destroy()

    @staticmethod
    def on_frame_configure(canvas):
        """
        Helper function for the scroll bar.

        :param canvas: Canvas that the scroll bar operates on.
        :return: None.
        """
        canvas.configure(scrollregion=canvas.bbox("all"))

    def select_all(self):
        """
        Button callback. Selects all of the checkboxes.

        :return: None.
        """
        for i in self.column_list_boolean:
            i.set(True)

    def select_none(self):
        """
        Button callback. Deselects all of the checkboxes.

        :return: None.
        """
        for i in self.column_list_boolean:
            i.set(False)


if __name__ == '__main__':
    root = tk.Tk()
    root.wm_title('Database Manager')
    root.resizable(width=False, height=False)
    root.config()
    app = App(root)
    root.mainloop()
