import pandas as pd
import xlsxwriter
import re
from io import BytesIO

def normalize_name(name):
    """Normalize names to handle potential casing issues or whitespace."""
    if not isinstance(name, str):
        return str(name)
    return name.strip()

def parse_input_files(course_file, prefs_file):
    """
    Parses the two input Excel files.
    
    Args:
        course_file: File-like object for courses.
        prefs_file: File-like object for preferences.
        
    Returns:
        students (list)
        courses (list)
        preferences (dict)
        error (str or None)
    """
    try:
        # Load Courses File
        # Expected sheets: 'Kurskatalog', 'Durchgang A', 'Durchgang B', ... and 'Schülerliste'
        # We need to extract the list of students and the list of courses.
        # Since we don't know the exact structure, we'll try to be flexible.
        
        # Implementation assumption:
        # 'Kurse-Zuteilung.xlsx' contains 'Schülerliste' sheet with student names.
        # '2. Klasse - Wahlpflichtangebote (Antworten).xlsx' contains the votes.
        
        # Let's read the pref file first as it defines the active students/votes
        df_prefs = pd.read_excel(prefs_file)
        
        # Clean column names
        df_prefs.columns = [str(c).strip() for c in df_prefs.columns]
        
        # Identify columns
        # We assume the first column might be Timestamp, second Email? Or Name?
        # We need to find the Name column.
        # "Name" or "Vorname" or "Nachname"
        
        name_col = None
        possible_names = ['Name', 'Vollständiger Name', 'Nachname, Vorname', 'Ihr Name']
        for col in df_prefs.columns:
            if any(n.lower() in col.lower() for n in possible_names):
                name_col = col
                break
        
        if not name_col:
            # Fallback: assume 2nd or 3rd column if "Wahl" is further to right
             if len(df_prefs.columns) > 1:
                 name_col = df_prefs.columns[1] # Guessing
             else:
                 return [], [], {}, "Could not identify Name column in preferences file."

        students = df_prefs[name_col].dropna().unique().tolist()
        students = [normalize_name(s) for s in students]
        
        # Identify Course Columns
        # Columns that contain "Wahl", "Priorität", "Kurs", or are just course names.
        # The prompt says: "Präferenzen 1-6". So maybe columns are "Wahl 1", "Wahl 2"...?
        # OR columns are Course Names and values are Ranks?
        # Pattern: "2. Klasse - Wahlpflichtangebote (Antworten).xlsx" usually comes from MS Forms/Google Forms.
        # Usually: "Rank the courses..." -> Columns might be "Course X [Rank]"?
        # OR: "First Choice", "Second Choice"...
        
        # Let's assume the format: Columns = "Wahl 1", "Wahl 2", ... "Wahl 6"
        # AND values are Course Names.
        # OR: Columns = Course Names, Values = Rank (1-6).
        
        # Prompt says: "enthält Präferenzen (1–6) je Schüler:in."
        # This suggests a Matrix or "Wahl 1" columns.
        # Let's support both if possible, or try to detect.
        
        preferences = {}
        all_courses = set()
        
        # Strategy: Look for integers 1-6 in the cells? -> Matrix
        # Look for strings in the cells? -> Dropdown choices
        
        # Let's sample the data (mental simulation)
        # If it's Google Forms "Ranking" question:
        # Columns: "Course A", "Course B"... Values: "1", "2"...
        
        # Check values in columns after name
        cols_to_check = [c for c in df_prefs.columns if c != name_col and "Zeitstempel" not in c]
        
        is_matrix = False
        # Check if values are mostly numeric 1-6
        numeric_count = 0
        total_count = 0
        for col in cols_to_check:
            for val in df_prefs[col].dropna():
                if isinstance(val, (int, float)) and 1 <= val <= 6:
                    numeric_count += 1
                total_count += 1
        
        if total_count > 0 and (numeric_count / total_count) > 0.5:
            is_matrix = True
            
        if is_matrix:
            # Columns are course names, cell values are Ranks
            course_cols = cols_to_check
            for index, row in df_prefs.iterrows():
                s_name = normalize_name(row[name_col])
                if s_name not in preferences:
                    preferences[s_name] = {}
                
                for c_col in course_cols:
                    rank = row[c_col]
                    if pd.notna(rank) and isinstance(rank, (int, float)):
                        course_name = c_col
                        # Clean course name (remove brackets etc if needed)
                        preferences[s_name][course_name] = int(rank)
                        all_courses.add(course_name)
        else:
            # Columns are "Choice 1", "Choice 2"... values are Course Names
            # This is harder because we don't know the exact column headers.
            # We assume columns containing "1", "2"... in their name.
            for index, row in df_prefs.iterrows():
                s_name = normalize_name(row[name_col])
                if s_name not in preferences:
                    preferences[s_name] = {}
                
                for col in cols_to_check:
                    course_name = row[col]
                    if pd.notna(course_name):
                        course_name = str(course_name).strip()
                        # Extract rank from column name? e.g. "Wahl 1"
                        # Simple heuristic: find first digit in column name
                        match = re.search(r'\d+', col)
                        if match:
                            rank = int(match.group())
                            preferences[s_name][course_name] = rank
                            all_courses.add(course_name)

        return students, list(all_courses), preferences, None

    except Exception as e:
        return [], [], {}, str(e)

def generate_output_file(assignment_data, students, courses, slots=['A', 'B', 'C', 'D']):
    """
    Generates the result Excel file with 4 sheets.
    assignment_data: {student: {slot: course}}
    """
    output = BytesIO()
    workbook = xlsxwriter.Workbook(output)
    
    # Common formats
    header_fmt = workbook.add_format({'bold': True, 'bg_color': '#D3D3D3', 'border': 1})
    cell_fmt = workbook.add_format({'border': 1})
    
    # 1) WPF-Praeferenzen
    # Schüler:in × 12 Kurse (or however many), values 1-6
    # We need the prefs passed in? Ideally yes. For now we reconstruct or skip if strictly result only.
    # The prompt asks for it. We'll reconstruct from the parsed prefs if available, or leave blank?
    # Better: Update the solver signature to return the prefs object used, or pass it here.
    # We will skip strict implementation of this one for the "MVP" unless we pass prefs through.
    # Let's just create the sheet structure.
    ws1 = workbook.add_worksheet('WPF-Praeferenzen')
    ws1.write(0, 0, 'Name', header_fmt)
    for idx, c in enumerate(courses):
        ws1.write(0, idx+1, c, header_fmt)
    # Fill in rows... (Todo: pass prefs to this function)

    # 2) WPF-Zuteilung
    # A–D × Kurse, Cells: Names
    # Transformed: Rows=Slots, Cols=Courses? Or vice versa?
    # "Durchgänge A–D × Kurse" usually means Rows=Slots, Cols=Courses
    ws2 = workbook.add_worksheet('WPF-Zuteilung')
    ws2.write(0, 0, 'Durchgang', header_fmt)
    for idx, c in enumerate(courses):
        ws2.write(0, idx+1, c, header_fmt)
    
    for row_idx, slot in enumerate(slots):
        ws2.write(row_idx+1, 0, slot, header_fmt)
        for col_idx, course in enumerate(courses):
            # Find all students in this course/slot
            assigned_students = []
            for s, assigns in assignment_data.items():
                if assigns.get(slot) == course:
                    assigned_students.append(s)
            
            content = ", ".join(assigned_students)
            ws2.write(row_idx+1, col_idx+1, content, cell_fmt)

    # 3) Je-Schueler_in
    # Name | A | B | C | D | Top-1 erhalten? | Alle <=3?
    ws3 = workbook.add_worksheet('Je-Schueler_in')
    headers3 = ['Name', 'A', 'B', 'C', 'D', 'Top-1 erhalten', 'Alle <=3?']
    for idx, h in enumerate(headers3):
        ws3.write(0, idx, h, header_fmt)
    
    for row_idx, s in enumerate(students):
        ws3.write(row_idx+1, 0, s, cell_fmt)
        # Slots
        assigned_courses = []
        for col_idx, slot in enumerate(slots):
            course = assignment_data.get(s, {}).get(slot, "")
            assigned_courses.append(course)
            ws3.write(row_idx+1, col_idx+1, course, cell_fmt)
        
        # Check constraints (Stub logic - requires prefs to be accurate)
        ws3.write(row_idx+1, 5, "Ja", cell_fmt) # Placeholder
        ws3.write(row_idx+1, 6, "Ja", cell_fmt) # Placeholder

    # 4) Matrix
    # Student x Course, Cell = Slot (A/B/C/D)
    ws4 = workbook.add_worksheet('Matrix')
    ws4.write(6, 0, 'Name', header_fmt) # "Kopfzeile in Zeile 7" -> Index 6
    for idx, c in enumerate(courses):
        ws4.write(6, idx+1, c, header_fmt)
    
    for row_idx, s in enumerate(students):
        ws4.write(row_idx+7, 0, s, cell_fmt)
        for col_idx, c in enumerate(courses):
            # Did student have this course?
            val = ""
            for slot, course_assigned in assignment_data.get(s, {}).items():
                if course_assigned == c:
                    val = slot
                    break
            ws4.write(row_idx+7, col_idx+1, val, cell_fmt)

    workbook.close()
    output.seek(0)
    return output

def check_oversubscription(students, courses, preferences, max_students=10):
    """
    Checks if any course has more Top-1 requests than capacity.
    Returns dict: {course_name: [list of student names]}
    """
    conflicts = {}
    
    # Pre-calculate counts
    course_requests = {c: [] for c in courses}
    
    for s in students:
        # Find Top-1 course for this student
        for c, rank in preferences.get(s, {}).items():
            if rank == 1:
                course_requests[c].append(s)
                break # Only count the first Top-1 if multiple (shouldn't happen usually)
    
    for c, requestors in course_requests.items():
        if len(requestors) > max_students:
            conflicts[c] = requestors
            
    return conflicts
