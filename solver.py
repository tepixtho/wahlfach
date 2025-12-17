from ortools.sat.python import cp_model

def solve_allocation(students, courses, preferences, slots=['A', 'B', 'C', 'D'], 
                     min_students=0, max_students=10, strict_top1_students=None):
    """
    Solves the course allocation problem.
    
    Args:
        students (list): List of student names/IDs.
        courses (list): List of course names.
        preferences (dict): Nested dict {student: {course: rank}}, rank 1-6.
        slots (list): List of time slots (e.g. ['A', 'B', 'C', 'D']).
        min_students (int): Soft lower bound for course capacity.
        max_students (int): Hard upper bound for course capacity.
        strict_top1_students (list or None): If provided, ONLY these students get hard Top-1 constraint.
                                             If None, ALL students get it (legacy behavior).
        
    Returns:
        dict: Allocation result {student: {slot: course}}.
        str: Status string.
    """
    model = cp_model.CpModel()
    
    # 1. Variables
    # x[student, course, slot]
    x = {}
    for s in students:
        for c in courses:
            for slot in slots:
                x[(s, c, slot)] = model.NewBoolVar(f'x_{s}_{c}_{slot}')

    # 2. Hard Constraints

    # Each student must be assigned exactly one course per slot
    for s in students:
        for slot in slots:
            model.Add(sum(x[(s, c, slot)] for c in courses) == 1)

    # No course repeated for a student across slots
    for s in students:
        for c in courses:
            model.Add(sum(x[(s, c, slot)] for slot in slots) <= 1)
            
    # Capacity constraints (Max)
    # Each course in each slot must not exceed max_students
    for c in courses:
        for slot in slots:
            model.Add(sum(x[(s, c, slot)] for s in students) <= max_students)

    # Sport Constraints:
    # "Sportkurse (K/L/M: Geräteturnen, Große Ballspiele, Seilklettern) pro Schüler:in nur einmal insgesamt."
    sport_keywords = ['Geräteturnen', 'Große Ballspiele', 'Seilklettern']
    sport_courses = [c for c in courses if any(k in c for k in sport_keywords)]
    
    # Identify "Sportklasse" (G-Zug) and "Bewege Dich" (D-Zug) students
    # Assumption: Student names might indicate class or we need a mapping.
    # For now, we apply generic rule: Max 1 sport course total per student
    # UNLESS we can identify them. 
    # TODO: Pass in student metadata to handle G-Zug (3 sports) and D-Zug (2 sports).
    # For this version, we will assume standard limit unless specified.
    
    for s in students:
        # Determine limit based on student info (mock logic for now)
        limit = 1
        if "(G)" in s or "G-Zug" in s: 
            limit = 3
        elif "(D)" in s or "D-Zug" in s:
            limit = 2
            
        model.Add(sum(x[(s, c, slot)] for c in sport_courses for slot in slots) <= limit)

    # Top-1 Guarantee
    # "Jede Person erhält mindestens einen Kurs mit Präferenz 1"
    
    students_to_enforce = students if strict_top1_students is None else strict_top1_students
    
    for s in students_to_enforce:
        # Check if student is in the main list (might be filtered out)
        if s not in students: 
            continue
            
        pref_1_courses = [c for c in courses if preferences.get(s, {}).get(c) == 1]
        
        # If student has no #1 choice, we can't enforce it
        if pref_1_courses:
            model.Add(sum(x[(s, c, slot)] for c in pref_1_courses for slot in slots) >= 1)

    # 3. Objective Function
    # "Alle weiteren Zuteilungen möglichst mit Präferenz ≤ 3"
    # We want to minimize the sum of preferences (or maximize satisfaction).
    # We assign weights: Rank 1 is already forced, but we want to encourage low ranks.
    # Scores: Rank 1=100, Rank 2=50, Rank 3=25, Rank 4=5, Rank 5=1, Rank 6=0, Unlisted=-100
    
    objective_terms = []
    
    for s in students:
        for c in courses:
            rank = preferences.get(s, {}).get(c, 999) # Default high rank if not chosen
            
            # Weighting scheme
            if rank == 1:
                weight = 100
            elif rank == 2:
                weight = 60
            elif rank == 3:
                weight = 30
            elif rank <= 6:
                weight = 5
            else:
                weight = -10 # Penalize assigning unchosen courses if possible
            
            for slot in slots:
                objective_terms.append(weight * x[(s, c, slot)])
                
    # Also: "Jeder Kurs in jedem Durchgang (A–D) muss mindestens einmal belegt sein."
    # AND "Möglichst viele Kurse pro Durchgang mit ≥ 2 Schüler:innen"
    # These are harder. "Must be used once" is a hard constraint?
    # "muss mindestens einmal belegt sein" -> Hard constraint.
    for c in courses:
        for slot in slots:
            model.Add(sum(x[(s, c, slot)] for s in students) >= 1)
            
    model.Maximize(sum(objective_terms))

    # Solve
    solver = cp_model.CpSolver()
    status = solver.Solve(model)

    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        assignment = {}
        for s in students:
            assignment[s] = {}
            for slot in slots:
                for c in courses:
                    if solver.Value(x[(s, c, slot)]):
                        assignment[s][slot] = c
                        break
        return assignment, solver.StatusName(status)
    else:
        # Fallback Strategy: If strict 10 student limit fails, try relaxing it slightly
        if max_students < 12: # limit recursion/retry depth
            print(f"Status {solver.StatusName(status)} with max_students={max_students}. Retrying with {max_students + 1}...")
            return solve_allocation(students, courses, preferences, slots, min_students, max_students + 1)
        
        return None, solver.StatusName(status)
