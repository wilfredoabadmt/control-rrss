import openpyxl, os

path = r'D:\Doc GAMEA\Documents\GitHub\Control RRSS\DAtos_Normalizados_Img_Coorporativa.xlsx'
print('Exists:', os.path.exists(path))
print('Size:', os.path.getsize(path), 'bytes')

wb = openpyxl.load_workbook(path, read_only=True)
print('Sheets:', wb.sheetnames)

for sheet_name in wb.sheetnames:
    print('\n--- Sheet: {} ---'.format(sheet_name))
    ws = wb[sheet_name]
    print('Dimensions:', ws.dimensions)
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i < 15:
            print('  Row {}: {}'.format(i, row))
        else:
            break

wb.close()
print('\n=== Done ===')