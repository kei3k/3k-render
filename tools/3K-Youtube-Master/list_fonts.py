import matplotlib.font_manager

def list_fonts():
    fonts = matplotlib.font_manager.findSystemFonts(fontpaths=None, fontext='ttf')
    print("=== Available Fonts on System ===")
    for f in sorted(fonts):
        try:
            name = matplotlib.font_manager.FontProperties(fname=f).get_name()
            print(f"Name: {name} | Path: {f}")
        except:
            continue
    print("=================================")
    print("Use the 'Path' or 'Name' in your config.json 'font' field.")

if __name__ == "__main__":
    list_fonts()
