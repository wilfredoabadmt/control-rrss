import openpyxl
import os
import json

excel_path = r'D:\\Doc GAMEA\\Documents\\GitHub\\Control RRSS\\DAtos_Normalizados_Img_Coorporativa.xlsx'

print(f"=== File Analysis ===")
print(f"Path: {excel_path}")
print(f"Exists: {os.path.exists(excel_path)}")
print(f"Size: {os.path.getsize(excel_path)} bytes")

print("\n=== Loading Workbook ===")
try:
    wb = openpyxl.load_workbook(excel_path, read_only=True)
    print(f"Sheet names: {wb.sheetnames}")

    all_data = {}
    for sheet_name in wb.sheetnames:
        print(f"\n--- Sheet: {sheet_name} ---")
        ws = wb[sheet_name]

        # Get dimensions
        print(f"Dimensions: {ws.dimensions}")

        # Read all data
        data = []
        for row in ws.iter_rows(values_only=True):
            data.append(row)

        all_data[sheet_name] = data

        # Display sample
        if len(data) > 0:
            print(f"Columns: {len(data[0])}")
            print("\nFirst 10 rows:")
            for i, row in enumerate(data[:10]):
                print(f"  Row {i}: {row}")

    wb.close()

    # Save structured data to JSON for analysis
    output_path = r'D:\\Doc GAMEA\\Documents\\GitHub\\Control RRSS\\excel_data.json'
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(all_data, f, indent=2, ensure_ascii=False)

    print(f"\n=== Data saved to: {output_path} ===")

except Exception as e:
    print(f"Error: {e}")
    # Save error info
    with open(r'D:\\Doc GAMEA\\Documents\\GitHub\\Control RRSS\\excel_error.json', 'w', encoding='utf-8') as f:
        json.dump({"error": str(e)}, f, indent=2)
