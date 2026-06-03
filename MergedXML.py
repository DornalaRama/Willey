import glob
from lxml import etree

root = etree.Element("articles")

for file in glob.glob(r"C:\Springer\*.xml"):
    try:
        print("Processing:", file)

        parser = etree.XMLParser(recover=True)

        tree = etree.parse(file, parser)
        root.append(tree.getroot())

    except Exception as e:
        print("FAILED:", file)
        print(e)

merged = etree.ElementTree(root)

merged.write(
    r"C:\Springer\merged.xml",
    pretty_print=True,
    xml_declaration=True,
    encoding="utf-8"
)

print("Merged successfully")