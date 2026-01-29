document.addEventListener('DOMContentLoaded', () => {
    const form = document.getElementById('uploadForm');
    const fileInput = document.getElementById('fileInput');
    const chooseButton = document.getElementById('chooseButton');
    const compressionTypeSelect = document.getElementById('compressionTypeSelect');
    const methodGroup = document.getElementById('methodGroup');
    const methodSelect = document.getElementById('methodSelect');
    const qualityControl = document.getElementById('qualityControl');
    const qualitySlider = document.getElementById('quality');
    const qualityValueSpan = document.getElementById('qVal');
    const statusText = document.getElementById('uploadStatus');
    const fileNameDisplay = document.getElementById('fileNameDisplay');

    const resultDiv = document.getElementById('result');
    const origImg = document.getElementById('origImg');
    const outImg = document.getElementById('outImg');
    const origSizeP = document.getElementById('origSize');
    const outSizeP = document.getElementById('outSize');
    const downloadLink = document.getElementById('downloadLink');

    const metricOrigSize = document.getElementById('metricOrigSize');
    const metricOutSize = document.getElementById('metricOutSize');
    const metricSaved = document.getElementById('metricSaved');
    const ratioTd = document.getElementById('ratio');
    const qualityUsedTd = document.getElementById('qualityUsed');

    const methods = {
        lossy: [
            { value: 'quant', text: 'Lượng tử hóa véc-tơ (VQ)' }
        ],
        lossless: [
            { value: 'huffman', text: 'Huffman (Mô phỏng)' },
            { value: 'lzw', text: 'LZW (GIF)' },
            { value: 'rlc', text: 'RLC (Mô phỏng)' }
        ]
    };

    if (chooseButton) {
        chooseButton.addEventListener('click', () => fileInput && fileInput.click());
    }

    if (fileInput) {
        fileInput.addEventListener('change', () => {
            if (!fileInput.files || !fileInput.files[0]) {
                if (fileNameDisplay) fileNameDisplay.textContent = '';
                return;
            }
            let name = fileInput.files[0].name;
            if (name.length > 40) {
                name = name.slice(0, 37) + '...';
            }
            if (fileNameDisplay) {
                fileNameDisplay.textContent = `Ảnh đã tải lên: ${name}`;
            }
        });
    }

    compressionTypeSelect.addEventListener('change', () => {
        const selectedType = compressionTypeSelect.value;
        methodSelect.innerHTML = ''; // Clear existing options

        if (selectedType && methods[selectedType]) {
            methodGroup.classList.remove('hidden');
            methods[selectedType].forEach(method => {
                const option = document.createElement('option');
                option.value = method.value;
                option.textContent = method.text;
                methodSelect.appendChild(option);
            });
            // Trigger change to update quality slider visibility
            methodSelect.dispatchEvent(new Event('change'));
        } else {
            methodGroup.classList.add('hidden');
            qualityControl.classList.add('hidden');
        }
    });

    methodSelect.addEventListener('change', () => {
        const isLossy = ['quant'].includes(methodSelect.value);
        qualityControl.classList.toggle('hidden', !isLossy);
    });

    qualitySlider.addEventListener('input', () => {
        qualityValueSpan.textContent = qualitySlider.value;
    });

    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        const submitBtn = form.querySelector('button[type="submit"]');
        const file = fileInput.files[0];
        if (!file) {
            alert('Vui lòng chọn một file ảnh trước.');
            return;
        }
        if (!methodSelect.value) {
            alert('Vui lòng chọn thuật toán nén.');
            return;
        }

        if (statusText) {
            statusText.textContent = 'Đang tải và nén ảnh...';
            statusText.className = 'upload-status';
        }
        if (submitBtn) {
            submitBtn.disabled = true;
            submitBtn.textContent = 'Đang nén...';
        }

        const formData = new FormData();
        formData.append('file', file);
        formData.append('method', methodSelect.value);
        formData.append('quality', qualitySlider.value);

        try {
            const response = await fetch('/compress', {
                method: 'POST',
                body: formData,
            });

            if (!response.ok) {
                const err = await response.json();
                throw new Error(err.error || 'Lỗi từ server.');
            }

            const data = await response.json();
            displayResults(data);
            if (statusText) {
                statusText.textContent = 'Nén ảnh thành công!';
                statusText.className = 'upload-status success';
            }
        } catch (error) {
            alert(`Đã có lỗi xảy ra: ${error.message}`);
            if (statusText) {
                statusText.textContent = 'Có lỗi khi nén ảnh. Vui lòng thử lại.';
                statusText.className = 'upload-status error';
            }
        } finally {
            if (submitBtn) {
                submitBtn.disabled = false;
                submitBtn.textContent = 'Bắt đầu nén';
            }
        }
    });

    function displayResults(data) {
        resultDiv.classList.remove('hidden');

        origImg.src = data.orig_url + '?t=' + Date.now();
        origSizeP.textContent = `Dung lượng: ${formatBytes(data.orig_size)}`;

        if (data.out_url) {
            outImg.src = data.out_url + '?t=' + Date.now();
            outImg.style.display = 'block';
            outSizeP.textContent = `Dung lượng: ${formatBytes(data.out_size)}`;

            if (downloadLink) {
                downloadLink.href = data.out_url;
                // Đặt tên file tải về giống tên lưu trong lịch sử: "tên gốc nen.ext"
                const fname = data.download_name || 'compressed_image';
                downloadLink.setAttribute('download', fname);
                downloadLink.classList.remove('hidden');
            }
        } else {
            outImg.style.display = 'none';
            outSizeP.textContent = 'Không có ảnh đầu ra (mô phỏng).';

            if (downloadLink) {
                downloadLink.classList.add('hidden');
            }
        }

        metricOrigSize.textContent = formatBytes(data.orig_size);
        metricOutSize.textContent = data.out_size ? formatBytes(data.out_size) : 'N/A';
        if (metricSaved) {
            let savedBytes = 0;
            if (data.out_size && data.out_size > 0 && data.orig_size && data.orig_size > data.out_size) {
                savedBytes = data.orig_size - data.out_size;
            }
            metricSaved.textContent = savedBytes > 0 ? formatBytes(savedBytes) : '0 Bytes';
        }
        ratioTd.textContent = data.ratio ? data.ratio : 'N/A';
        qualityUsedTd.textContent = data.quality ? data.quality : 'Không áp dụng';
    }

    function formatBytes(bytes, decimals = 2) {
        if (bytes === 0) return '0 Bytes';
        const k = 1024;
        const dm = decimals < 0 ? 0 : decimals;
        const sizes = ['Bytes', 'KB', 'MB', 'GB', 'TB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(dm)) + ' ' + sizes[i];
    }

    // Initial state
    methodGroup.classList.add('hidden');
    qualityControl.classList.add('hidden');
});
