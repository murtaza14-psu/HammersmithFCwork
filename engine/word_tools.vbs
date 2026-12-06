' Uses Microsoft Word (if installed) to measure the page of every contents entry and to export a PDF of the report.
'   cscript //nologo word_tools.vbs <docx> <pdf or ""> <bookmarks.txt> <pages.json>
' bookmarks.txt: one bookmark name per line; pages.json receives [page, page, ...] in the same order.
' Exit codes: 0 ok, 2 Word is not installed, 3 Word failed.
Option Explicit

Dim args, docxPath, pdfPath, bmPath, outPath, fso, app, doc, ts, line, pages, pg, outFile, failed, msg

Set args = WScript.Arguments
If args.Count < 4 Then
    WScript.StdOut.WriteLine "usage: word_tools.vbs docx pdf bookmarks.txt pages.json"
    WScript.Quit 3
End If
docxPath = args(0)
pdfPath = args(1)
bmPath = args(2)
outPath = args(3)
Set fso = CreateObject("Scripting.FileSystemObject")

On Error Resume Next
Set app = CreateObject("Word.Application")
If Err.Number <> 0 Then
    WScript.StdOut.WriteLine "NO_WORD"
    WScript.Quit 2
End If
On Error GoTo 0

failed = False
msg = ""
On Error Resume Next
app.Visible = False
app.DisplayAlerts = 0
Set doc = app.Documents.Open(docxPath, False, True, False)
If Err.Number <> 0 Then
    failed = True
    msg = "open: " & Err.Description
    Err.Clear
End If

If Not failed Then
    doc.Repaginate
    pages = ""
    Set ts = fso.OpenTextFile(bmPath, 1)
    Do While Not ts.AtEndOfStream
        line = Trim(ts.ReadLine)
        If Len(line) > 0 Then
            If doc.Bookmarks.Exists(line) Then
                pg = doc.Bookmarks(line).Range.Information(3)
            Else
                pg = 1
            End If
            If Len(pages) > 0 Then pages = pages & ","
            pages = pages & CStr(pg)
        End If
    Loop
    ts.Close
    Set outFile = fso.CreateTextFile(outPath, True)
    outFile.Write "[" & pages & "]"
    outFile.Close
    If Err.Number <> 0 Then
        failed = True
        msg = "pages: " & Err.Description
        Err.Clear
    End If
End If

If Not failed And Len(pdfPath) > 0 Then
    doc.ExportAsFixedFormat pdfPath, 17
    If Err.Number <> 0 Then
        failed = True
        msg = "pdf: " & Err.Description
        Err.Clear
    End If
End If

doc.Close False
Err.Clear
If app.Documents.Count = 0 Then app.Quit
Err.Clear
On Error GoTo 0

If failed Then
    WScript.StdOut.WriteLine "WORD_ERROR " & msg
    WScript.Quit 3
End If
WScript.Quit 0
