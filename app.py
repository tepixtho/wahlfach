from flask import Flask, render_template, request, send_file, flash, redirect, url_for, session
import os
import json
from solver import solve_allocation
from utils import parse_input_files, generate_output_file, check_oversubscription
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'super-secret-key-change-me'
app.config['UPLOAD_FOLDER'] = '/tmp/uploads'

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Store global state or session based? 
# For simplicity with just files, we might need to store the parsed data briefly.
# Ideally use session or server-side cache. For MVP, we'll re-parse or store in global (single user assumption safe for local tool).
# But better: Store serialized data in session or temp file.
# Let's use a temp global store for this "local tool" context.
DATA_STORE = {} 

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_files():
    if 'file_courses' not in request.files or 'file_prefs' not in request.files:
        flash('Bitte beide Dateien hochladen!')
        return redirect(url_for('index'))
    
    file_courses = request.files['file_courses']
    file_prefs = request.files['file_prefs']
    
    if file_courses.filename == '' or file_prefs.filename == '':
        flash('Keine Datei ausgewählt!')
        return redirect(url_for('index'))

    # Parse
    students, courses, preferences, error = parse_input_files(file_courses, file_prefs)
    
    if error:
        flash(f'Fehler beim Lesen der Dateien: {error}')
        return redirect(url_for('index'))
        
    if not students:
        flash('Keine Schüler gefunden. Bitte Datei überprüfen.')
        return redirect(url_for('index'))
        
    # Check for conflicts check_oversubscription(students, courses, preferences)
    conflicts = check_oversubscription(students, courses, preferences)
    
    # Store data for next steps
    DATA_STORE['students'] = students
    DATA_STORE['courses'] = courses
    DATA_STORE['preferences'] = preferences
    DATA_STORE['conflicts'] = conflicts
    
    if conflicts:
        return render_template('conflict.html', conflicts=conflicts)
        
    # No conflicts? Proceed to solve directly
    assignment, status = solve_allocation(students, courses, preferences)
    
    if not assignment:
        flash(f'Lösung konnte nicht gefunden werden. Status: {status}')
        return redirect(url_for('index'))

    # Generate Output
    output_io = generate_output_file(assignment, students, courses)
    
    return send_file(
        output_io,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name='WPF-Zuteilung-Variante-Top1-hard-LE3-soft-mit-Blatt4.xlsx'
    )

@app.route('/resolve', methods=['POST'])
def resolve_conflicts():
    students = DATA_STORE.get('students')
    courses = DATA_STORE.get('courses')
    preferences = DATA_STORE.get('preferences')
    conflicts = DATA_STORE.get('conflicts')
    
    if not students:
        flash("Sitzung abgelaufen. Bitte neu hochladen.")
        return redirect(url_for('index'))

    # Gather the "Winners"
    # The form sends "priority_students_COURSENAME" = [list of names]
    
    strict_top1_students = set()
    
    # Logic: 
    # 1. Start with ALL students.
    # 2. For each conflict course, we only KEEP the selected ones in the "strict set".
    # 3. For non-conflict courses, everyone is safe (keep in strict set).
    
    # Wait, simpler logic:
    # Pass `strict_top1_students` to solver.
    # If a student is in this list -> Hard Constraint.
    # If not -> Soft Constraint.
    
    # Who should be in the strict list?
    # - Students whose Top-1 choice was NOT a conflict -> They are safe.
    # - Students whose Top-1 choice WAS a conflict -> ONLY if selected in UI.
    
    for s in students:
        # What is s's Top 1?
        top1_course = None
        for c, rank in preferences.get(s, {}).items():
            if rank == 1:
                top1_course = c
                break
        
        if top1_course:
            if top1_course in conflicts:
                # Check if chosen in form
                # Form keys: priority_students_{course_name}
                # Warning: Course name might contain spaces/weird chars. 
                # Ideally we used IDs, but we iterate.
                
                selected = request.form.getlist(f'priority_students_{top1_course}')
                if s in selected:
                    strict_top1_students.add(s)
            else:
                # No conflict course, so safe to enforce
                strict_top1_students.add(s)
        else:
            # No Top 1 choice? No constraint needed really.
            pass

    # Solve with strict list
    assignment, status = solve_allocation(
        students, courses, preferences, 
        strict_top1_students=list(strict_top1_students)
    )
    
    if not assignment:
        flash(f'Lösung konnte nicht gefunden werden. Status: {status}')
        return redirect(url_for('index'))

    output_io = generate_output_file(assignment, students, courses)
    
    return send_file(
        output_io,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name='WPF-Zuteilung-Resloved.xlsx'
    )

if __name__ == '__main__':
    app.run(debug=True, port=5000)
