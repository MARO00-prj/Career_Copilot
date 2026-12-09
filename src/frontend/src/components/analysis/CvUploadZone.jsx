import { useRef, useState } from 'react';
import { UploadCloud, FileText, Trash2, RefreshCw } from 'lucide-react';
import { APP_CONFIG } from '../../config/env.js';
import { formatFileSize, validateCvFile } from '../../utils/validation.js';
import { Alert, Button } from '../ui/index.js';

export function CvUploadZone({
  file,
  onFileSelect,
  onFileRemove,
  disabled = false,
  uploadStatus = null,
}) {
  const inputRef = useRef(null);
  const [isDragging, setIsDragging] = useState(false);
  const [validationError, setValidationError] = useState('');

  const handleCandidateFile = (candidate) => {
    setValidationError('');
    if (!candidate) return;
    const result = validateCvFile(candidate);
    if (!result.valid) {
      setValidationError(result.error);
      return;
    }
    onFileSelect(candidate);
  };

  const handleInputChange = (e) => {
    handleCandidateFile(e.target.files?.[0]);
    e.target.value = '';
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setIsDragging(false);
    if (disabled) return;
    handleCandidateFile(e.dataTransfer.files?.[0]);
  };

  const handleRemove = () => {
    setValidationError('');
    onFileRemove();
  };

  return (
    <div className="space-y-3">
      {validationError && <Alert variant="error">{validationError}</Alert>}

      {!file ? (
        <div
          role="button"
          tabIndex={disabled ? -1 : 0}
          aria-disabled={disabled}
          aria-label="Upload CV file in PDF or DOCX format"
          onClick={() => !disabled && inputRef.current?.click()}
          onKeyDown={(e) => {
            if (!disabled && (e.key === 'Enter' || e.key === ' ')) {
              e.preventDefault();
              inputRef.current?.click();
            }
          }}
          onDragOver={(e) => {
            e.preventDefault();
            if (!disabled) setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className={`flex flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition ${
            disabled
              ? 'cursor-not-allowed border-slate-200 bg-slate-100/70 opacity-60'
              : isDragging
                ? 'border-[#4F46E5] bg-brand-50/70'
                : 'border-slate-300 bg-slate-50/60 hover:border-[#4F46E5] hover:bg-brand-50/30'
          }`}
        >
          <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-[#4F46E5]/10 text-[#4F46E5]">
            <UploadCloud className="h-6 w-6" aria-hidden="true" />
          </div>
          <p className="mt-3 text-sm font-semibold text-ink">
            Drag and drop your CV here, or{' '}
            <span className="text-[#4F46E5] underline">browse files</span>
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Accepted formats: PDF, DOCX &middot; Maximum size: {APP_CONFIG.maxCvSizeMb} MB
          </p>
        </div>
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-brand-200 bg-brand-50/50 p-4">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#4F46E5] text-white">
              <FileText className="h-5 w-5" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-ink">{file.name}</p>
              <p className="mt-0.5 text-xs text-slate-600">
                {formatFileSize(file.size)}
                {uploadStatus ? ` · ${uploadStatus}` : ' · Ready to upload'}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={disabled}
              onClick={() => inputRef.current?.click()}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Replace
            </Button>
            <Button
              variant="ghost"
              size="sm"
              disabled={disabled}
              onClick={handleRemove}
              aria-label="Remove selected CV"
              className="text-red-700 hover:bg-red-50 hover:text-red-800"
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
              Remove
            </Button>
          </div>
        </div>
      )}

      <input
        ref={inputRef}
        type="file"
        accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        onChange={handleInputChange}
        className="hidden"
        tabIndex={-1}
      />
    </div>
  );
}
