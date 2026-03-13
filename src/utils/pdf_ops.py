import pypdf
import os
# import fitz

def extract_pages_from_pdf(source_file, target_file, start_page_index, end_page_index):
    with open(source_file, 'rb') as input_file:
        pdf_reader = pypdf.PdfReader(input_file)
        pdf_writer = pypdf.PdfWriter()

        # +1 because end range will not be used
        for page_number in range(start_page_index, min(end_page_index+1, len(pdf_reader.pages))):
            page = pdf_reader.pages[page_number]
            pdf_writer.add_page(page)

        with open(target_file, 'wb') as output_file:
            pdf_writer.write(output_file)
  
######
# extract page as image to be test in future when use, uncomment fitz & function before use            
######

# def extract_page_as_images(source_file, target_path, file_ext='png', start_page=None, end_page=None):
    
#     docs = fitz.open(source_file)
#     zoom = 4
#     mat = fitz.Matrix(zoom, zoom)
#     page_count = 0
#     # Count variable is to get the number of pages in the pdf
#     for page in docs:
#         page_count += 1

#     start_page = 1 if start_page is None else start_page
#     end_page = page_count if start_page is None else end_page
    
#     base_file_name = os.path.basename(source_file)[0:-4]
#     for i in range(start_page-1, end_page):
#         image_file = f"{target_path}{base_file_name}_{i+1}.{file_ext}"
#         page = docs.load_page(i)
#         pix = page.get_pixmap(matrix=mat)
#         pix.save(image_file)
        
#     docs.close()           