def split(turns,seconds):
    sessions=[]
    for i,t in enumerate(turns):
        if not i or t.barrier or not 0<=t.gap(turns[i-1])<seconds:
            sessions.append([])
        t.sid=len(sessions)
        sessions[-1].append(t)
    return sessions
