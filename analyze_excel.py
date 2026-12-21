import openpyxl
import os

excel_path = r'D:\Doc GAMEA\Documents\GitHub\Control RRSS\DAtos_Normalizados_Img_Coorporativa.xlsx'

print('File exists:', os.path.exists(excel_path))
print('File size:', os.path.getsize(excel_path), 'bytes')

wb = openpyxl.load_workbook(excel_path, read_only=True)
print('Sheet names:', wb.sheetnames)

for sheet_name in wb.sheetnames:
    print('\n--- Sheet: {} ---'.format(sheet_name))
    ws = wb[sheet_name]
    print('Dimensions:', ws.dimensions)

    # Read first 15 rows
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i < 15:
            print('  Row {}: {}'.format(i, row))
        else:
            break

wb.close()
print('\n=== Done ===')