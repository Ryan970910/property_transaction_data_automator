def set_column_best_fit(ws, start_row, factor=1, fixed=0, columns_max_width=None):
    # This function created because bestFit function in this library is not working
    # factor depend font size to size. default 1
    
    for column_cells in ws.columns:
        length = max(len(str(cell.value)) for cell in column_cells[start_row: len(column_cells)])
        length = (length) * factor + fixed
        print(f'Best fit on column {column_cells[0].column_letter}')
        if columns_max_width is not None:
            if column_cells[0].column_letter in columns_max_width:
                # existing column width > max_width => set max_width
                if ws.column_dimensions[column_cells[0].column_letter].width > columns_max_width[column_cells[0].column_letter]:
                    ws.column_dimensions[column_cells[0].column_letter].width = columns_max_width[column_cells[0].column_letter]
                # existing cell content max length > max_width => set max_width                    
                if length > columns_max_width[column_cells[0].column_letter]:
                    length = columns_max_width[column_cells[0].column_letter]
        
        if length > ws.column_dimensions[column_cells[0].column_letter].width:
            ws.column_dimensions[column_cells[0].column_letter].width = length