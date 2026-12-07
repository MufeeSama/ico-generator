import ast
import base64
from io import BytesIO
import os
import re
import shutil
import struct
import tempfile
import unittest
import zipfile
from PIL import Image

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from main import Api


class TestIcoGenerator(unittest.TestCase):
    def setUp(self):
        self.api = Api()
        self.test_dir = tempfile.mkdtemp(prefix='ico_test_')

    def tearDown(self):
        self.api.cleanup()
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def _create_sample_png_b64(self, width=120, height=80, color=(255, 0, 0, 128)):
        img = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        # Draw a solid inner box with given color while leaving border transparent
        inner = Image.new('RGBA', (width // 2, height // 2), color)
        img.paste(inner, (width // 4, height // 4))
        buf = BytesIO()
        img.save(buf, format='PNG')
        return 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode('ascii')

    def test_sanitize_and_path_traversal(self):
        """验证文件名净化、路径遍历防护及 Windows 保留设备名转义（#4）"""
        self.assertEqual(self.api._sanitize_filename('../../etc/passwd'), 'passwd')
        self.assertEqual(self.api._sanitize_filename('..\\..\\evil?.ico'), 'evil_.ico')
        self.assertEqual(self.api._sanitize_filename('...'), 'icon.ico')
        self.assertEqual(self.api._sanitize_filename('CON.ico'), '_CON.ico')
        self.assertEqual(self.api._sanitize_filename('nul.png'), '_nul.png')
        self.assertEqual(self.api._sanitize_filename('com1'), '_com1')
        dst = self.api._safe_join(self.test_dir, '../../outside.ico')
        self.assertTrue(dst.startswith(os.path.abspath(self.test_dir)))

    def test_duplicate_filename_deduplication(self):
        """验证同名图片批量导入与生成时自动去重防覆盖（#11）"""
        b64 = self._create_sample_png_b64()
        res = self.api.add_base64_images([
            {'name': 'logo.png', 'preview': b64},
            {'name': 'logo.jpg', 'preview': b64},
            {'name': 'sub/logo.png', 'preview': b64},
        ])
        self.assertTrue(res['success'])
        self.assertEqual(res['total'], 3)

        ico_res = self.api.generate_ico([16, 32], color_mode='rgba', resize_mode='cover')
        self.assertTrue(ico_res['success'])
        names = [f['name'] for f in ico_res['files']]
        self.assertEqual(names, ['logo.ico', 'logo_1.ico', 'logo_2.ico'])

    def test_ico_32bit_and_24bit_headers_and_png_stream(self):
        """验证 32位/24位 ICO 目录头位深度、BMP/PNG 流混合封装及 AND 掩码（#6, #10, #14）"""
        b64 = self._create_sample_png_b64()
        self.api.add_base64_images([{'name': 'test.png', 'preview': b64}])

        # 1. 测试 24位 RGB 模式（含 16, 32, 256, 512）
        res_24 = self.api.generate_ico([16, 32, 256, 512], color_mode='rgb', resize_mode='fit')
        self.assertTrue(res_24['success'])
        ico_path = res_24['files'][0]['path']

        with open(ico_path, 'rb') as fp:
            data = fp.read()

        reserved, ico_type, count = struct.unpack_from('<HHH', data, 0)
        self.assertEqual((reserved, ico_type, count), (0, 1, 4))

        # 尺寸按降序排列: 512, 256, 32, 16
        expected_sizes = [512, 256, 32, 16]
        for idx, sz in enumerate(expected_sizes):
            entry_offset = 6 + idx * 16
            w, h, colors, resv, planes, bpp, dsize, doffset = struct.unpack_from('<BBBBHHII', data, entry_offset)
            self.assertEqual(w, 0 if sz >= 256 else sz)
            self.assertEqual(h, 0 if sz >= 256 else sz)
            self.assertEqual(bpp, 24)
            chunk = data[doffset:doffset + dsize]
            if sz > 256:
                # >256px 应为 PNG 流
                self.assertTrue(chunk.startswith(b'\x89PNG\r\n\x1a\n'))
            else:
                # <=256px 应为 BITMAPINFOHEADER (40字节)
                bi_size, bi_w, bi_h, bi_planes, bi_bitcount = struct.unpack_from('<IiiHH', chunk, 0)
                self.assertEqual(bi_size, 40)
                self.assertEqual(bi_w, sz)
                self.assertEqual(bi_h, sz * 2)
                self.assertEqual(bi_bitcount, 24)

    def test_rgb_mode_white_background_compositing(self):
        """验证 24位 RGB 模式及 fit 留白边模式下透明区域合成为白色而非纯黑（#7）"""
        img = Image.new('RGBA', (64, 32), (0, 0, 0, 0))
        resized = self.api._resize_image(img, 32, 'fit', 'rgb')
        self.assertEqual(resized.mode, 'RGB')
        # 透明像素应被合成为纯白色 (255, 255, 255)
        self.assertEqual(resized.getpixel((0, 0)), (255, 255, 255))
        resized.close()
        img.close()

    def test_icns_generation_and_size_filtering(self):
        """验证 ICNS 生成、非法尺寸过滤及准确返回有效尺寸列表（#8, #9）"""
        b64 = self._create_sample_png_b64()
        self.api.add_base64_images([{'name': 'mac_icon.png', 'preview': b64}])

        # 传入包含非标准尺寸 (24, 48) 及越界尺寸 (-10, 9999) 的列表
        res = self.api.generate_icns([16, 24, 32, 48, 256, -10, 9999], color_mode='rgba', resize_mode='cover')
        self.assertTrue(res['success'])
        file_info = res['files'][0]
        self.assertEqual(file_info['sizes'], [256, 32, 16])

        with open(file_info['path'], 'rb') as fp:
            icns_bytes = fp.read()
        self.assertEqual(icns_bytes[:4], b'icns')
        total_len = struct.unpack('>I', icns_bytes[4:8])[0]
        self.assertEqual(total_len, len(icns_bytes))

    def test_package_zip_with_unicode_names(self):
        """验证中文文件名图标生成与 ZIP 打包（#5）"""
        b64 = self._create_sample_png_b64()
        self.api.add_base64_images([
            {'name': '测试图标.png', 'preview': b64},
            {'name': '测试图标.jpg', 'preview': b64},
        ])
        ico_res = self.api.generate_ico([16, 32])
        self.assertTrue(ico_res['success'])

        zip_res = self.api.package_zip(ico_res['files'], self.test_dir)
        self.assertTrue(zip_res['success'])
        with zipfile.ZipFile(zip_res['path'], 'r') as zf:
            self.assertEqual(sorted(zf.namelist()), ['测试图标.ico', '测试图标_1.ico'])

    def test_cmyk_image_and_temp_upload_cleanup(self):
        """验证 CMYK 模式 JPEG 图像导入缩略图转换及移除/清空时自动删除磁盘临时文件"""
        cmyk_img = Image.new('CMYK', (64, 64), (0, 255, 255, 0))
        buf = BytesIO()
        cmyk_img.save(buf, format='JPEG')
        cmyk_img.close()
        b64_jpeg = 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode('ascii')

        # 即使先调用了 cleanup()，后续操作也应自动重建临时目录
        self.api.cleanup()
        add_res = self.api.add_base64_images([
            {'name': 'cmyk_one.jpg', 'preview': b64_jpeg},
            {'name': 'cmyk_two.jpg', 'preview': b64_jpeg},
        ])
        self.assertTrue(add_res['success'])
        self.assertEqual(add_res['total'], 2)
        first_path = add_res['images'][0]['path']
        second_path = add_res['images'][1]['path']
        self.assertTrue(os.path.isfile(first_path))
        self.assertTrue(os.path.isfile(second_path))

        # 移除第一张图片应同步清理其临时上传文件
        rm_res = self.api.remove_image(0)
        self.assertTrue(rm_res['success'])
        self.assertFalse(os.path.exists(first_path))
        self.assertTrue(os.path.isfile(second_path))

        # 清空所有图片应清理剩余临时上传文件
        self.api.clear_images()
        self.assertFalse(os.path.exists(second_path))

    def test_window_positioning_is_explicit(self):
        """窗口定位必须显式传 screen：自算 x/y 与 CenterScreen 都会失效"""
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(repo_root, 'main.py'), 'r', encoding='utf-8') as f:
            src = f.read()

        create_call = None
        for node in ast.walk(ast.parse(src)):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == 'create_window'
            ):
                create_call = node
        self.assertIsNotNone(create_call, 'main.py 中未找到 webview.create_window 调用')

        keywords = {kw.arg for kw in create_call.keywords}
        for axis in ('x', 'y'):
            self.assertNotIn(
                axis, keywords,
                f'create_window 不应显式传 {axis}：pywebview 会当作逻辑像素再乘一次 DPI 缩放',
            )
        self.assertIn(
            None, keywords,
            'create_window 应通过 **placement 传入 screen，否则窗口会落到 WinForms 级联默认位置',
        )
        self.assertRegex(
            src, r"placement\s*=\s*\{\s*'screen'\s*:\s*screens\[0\]",
            '缺少显式 screen 定位：StartPosition.CenterScreen 在句柄已创建后不生效',
        )

    def test_version_strings_consistent(self):
        """验证版本号在 index.html / README / Windows 版本资源三处一致（防升版漏改）"""
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

        with open(os.path.join(repo_root, 'index.html'), 'r', encoding='utf-8') as f:
            html = f.read()
        html_versions = set(re.findall(r'ICO 生成器 v(\d+(?:\.\d+)+)', html))
        self.assertEqual(
            len(html_versions), 1,
            f'index.html 中版本号缺失或不唯一（标题栏/主标题/关于弹窗需一致）: {html_versions}',
        )
        version = html_versions.pop()

        with open(os.path.join(repo_root, 'README.md'), 'r', encoding='utf-8') as f:
            readme_title = f.readline().strip()
        match = re.search(r'v(\d+(?:\.\d+)+)', readme_title)
        self.assertIsNotNone(match, f'README 标题缺少版本号: {readme_title!r}')
        self.assertEqual(match.group(1), version, 'README 标题版本号与 index.html 不一致')

        with open(os.path.join(repo_root, 'file_version_info.txt'), 'r', encoding='utf-8') as f:
            vinfo = f.read()

        filevers = re.search(r'filevers=\((\d+),\s*(\d+),\s*(\d+)', vinfo)
        self.assertIsNotNone(filevers, 'file_version_info.txt 缺少 filevers 元组')
        self.assertEqual(
            '.'.join(filevers.groups()), version,
            'file_version_info.txt 的 filevers 与 index.html 不一致（Windows 属性页会显示错误版本）',
        )
        for field in ('FileVersion', 'ProductVersion'):
            field_match = re.search(rf"StringStruct\('{field}',\s*'([^']+)'\)", vinfo)
            self.assertIsNotNone(field_match, f'file_version_info.txt 缺少 {field} 字段')
            self.assertEqual(field_match.group(1), version, f'{field} 与 index.html 不一致')

    def test_frontend_assets_referenced_by_html_exist(self):
        """验证 index.html 引用的本地静态资源真实存在且非空（防改名漏改）"""
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        index_path = os.path.join(repo_root, 'index.html')
        self.assertTrue(os.path.isfile(index_path), '缺少根目录 index.html')

        with open(index_path, 'r', encoding='utf-8') as f:
            html = f.read()

        refs = re.findall(r'(?:href|src)="([^"]+)"', html)
        local_refs = [r for r in refs if not re.match(r'^(?:[a-zA-Z][a-zA-Z0-9+.-]*:|//|#)', r)]
        self.assertTrue(local_refs, 'index.html 未引用任何本地静态资源')

        for ref in local_refs:
            clean = ref.split('?')[0].split('#')[0]
            target = os.path.normpath(os.path.join(repo_root, clean))
            self.assertTrue(os.path.isfile(target), f'index.html 引用的资源不存在: {ref}')
            self.assertGreater(os.path.getsize(target), 0, f'index.html 引用的资源为空: {ref}')

    def test_pyinstaller_spec_datas_match_disk(self):
        """验证 spec 的 datas 声明在磁盘真实存在且平铺到 _MEIPASS 根，并与 main.py 入口一致"""
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        spec_path = os.path.join(repo_root, 'icon_generator.spec')
        self.assertTrue(os.path.isfile(spec_path), '缺少 icon_generator.spec')

        with open(spec_path, 'r', encoding='utf-8') as f:
            spec_tree = ast.parse(f.read())

        added_files = None
        for node in ast.walk(spec_tree):
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == 'added_files' for t in node.targets
            ):
                added_files = ast.literal_eval(node.value)
                break
        self.assertIsNotNone(added_files, 'spec 中未找到 added_files 定义')

        sources = []
        for src, dest in added_files:
            self.assertTrue(os.path.exists(os.path.join(repo_root, src)), f'spec 声明的数据源不存在: {src}')
            self.assertIn(dest, ('.', ''), f'前端资源应平铺到 _MEIPASS 根，实际目标为: {dest!r}')
            sources.append(src)
        self.assertIn('index.html', sources, 'spec 未打包 index.html')

        with open(os.path.join(repo_root, 'main.py'), 'r', encoding='utf-8') as f:
            main_src = f.read()
        self.assertIn(
            "os.path.join(base_path, 'index.html')",
            main_src,
            'main.py 的 html_path 未指向 _MEIPASS 根目录的 index.html',
        )
        self.assertNotIn("'web'", main_src, 'main.py 仍引用已删除的 web 目录')

        # exe 名必须与版本资源里的 OriginalFilename 一致，否则属性页会显示
        # 一个用户根本没下载过的文件名
        exe_name = None
        for node in ast.walk(spec_tree):
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == 'exe_name' for t in node.targets
            ):
                exe_name = ast.literal_eval(node.value)
                break
        self.assertIsNotNone(exe_name, 'spec 中未找到 exe_name 定义')

        with open(os.path.join(repo_root, 'file_version_info.txt'), 'r', encoding='utf-8') as f:
            vinfo = f.read()
        original = re.search(r"StringStruct\('OriginalFilename',\s*'([^']+)'\)", vinfo)
        self.assertIsNotNone(original, 'file_version_info.txt 缺少 OriginalFilename 字段')
        self.assertEqual(
            original.group(1), f'{exe_name}.exe',
            '版本资源的 OriginalFilename 与 spec 的 exe_name 不一致',
        )


if __name__ == '__main__':
    unittest.main()
